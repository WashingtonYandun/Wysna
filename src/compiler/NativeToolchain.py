"""Native compiler processes and temporary artifacts, independent of CLI output."""
from dataclasses import dataclass
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time

from common.Platform import compiler_command, executable_name, native_stack_link_args

HTTP_TRANSPORT_SYMBOLS = (
    'wysna_host_http_request',
    'wysna_host_http_batch',
    'wysna_host_http_async_start',
    'wysna_host_http_async_finish',
    'wysna_host_http_async_cancel',
)


def source_uses_http_transport(c_source: str) -> bool:
    """Return True only when emitted C requires libcurl HTTP transport rather than async poll stubs."""
    return any(symbol in c_source for symbol in HTTP_TRANSPORT_SYMBOLS)


@dataclass(frozen=True)
class NativeBuildResult:
    output_path: str
    c_compile_ms: float
    link_ms: float
    cache_hits: dict | None = None
    toolchain_identity: dict | None = None


@dataclass(frozen=True)
class CompilerEmissionResult:
    source: str
    codegen_ms: float


class NativeCompilationError(Exception):
    """A failed process with the legacy label retained for presentation adapters."""

    def __init__(self, phase, label, stderr, returncode, *, stdout=""):
        super().__init__(stderr)
        self.phase = phase
        self.label = label
        self.stderr = stderr
        self.stdout = stdout
        self.returncode = returncode


class NativeToolchain:
    def __init__(self, repo_root):
        self.repo_root = os.fspath(repo_root)

    def build(self, c_source, output, sanitize=False, link_libraries=(), *, profile=None):
        """Compile C and explicit adapters, then link without owning caller inputs."""
        uses_http = source_uses_http_transport(c_source)
        if uses_http and 'WYSNA_HAS_HTTP' not in c_source:
            include = '#include "runtime/wysna_runtime.h"'
            if include in c_source:
                c_source = c_source.replace(include, '#define WYSNA_HAS_HTTP 1\n' + include, 1)
            else:
                c_source = '#define WYSNA_HAS_HTTP 1\n' + c_source
        curl_cflags, curl_libs = self._curl_flags() if uses_http else ([], [])
        sanitizer_flags = (
            ['-fsanitize=address,undefined', '-fno-omit-frame-pointer'] if sanitize else []
        )
        command = compiler_command()
        if profile not in (None, 'dev', 'release', 'size'):
            raise ValueError('Unknown C99 optimization profile: ' + str(profile))
        optimization = {'dev': '-O0', 'release': '-O3', 'size': '-Os'}.get(profile, '-O2')
        release_defines = ['-DWYSNA_PROFILE_RELEASE=1'] if profile == 'release' else []
        profile_flags = (
            ['-g', '-ffunction-sections', '-fdata-sections']
            if profile in ('dev', 'release')
            else ['-ffunction-sections', '-fdata-sections']
        )
        base = (command + ['-std=c99', optimization, f'-I{self.repo_root}'] + release_defines + profile_flags
                + curl_cflags + sanitizer_flags)
        output_path = executable_name(os.fspath(output))
        libraries = tuple(os.fspath(library) for library in link_libraries)
        clock_adapter = os.path.join(self.repo_root, 'bench', 'micro', 'clock_adapter.c')
        if ('wysna_benchmark_nanoseconds' in c_source
                and not any(lib.replace('\\', '/').endswith('clock_adapter.c') for lib in libraries)
                and os.path.isfile(clock_adapter)):
            libraries = libraries + (clock_adapter,)
        object_suffix = '.obj' if os.name == 'nt' else '.o'
        with tempfile.TemporaryDirectory(prefix='wysna-native-') as temporary:
            source_path = Path(temporary) / 'program.c'
            source_path.write_text(c_source, encoding='utf-8')
            object_path = str(Path(temporary) / ('program' + object_suffix))
            source_objects = {
                library: str(Path(temporary) / ('adapter-' + str(index) + object_suffix))
                for index, library in enumerate(libraries)
                if library.lower().endswith('.c') and os.path.isfile(library)
            }
            cache_hits = {}
            identity = None
            cache = None
            if profile and os.name != 'nt':
                from compiler.ArtifactCache import ArtifactCache
                from compiler.CObjectCache import compiler_identity, compile_cached_c
                identity = compiler_identity(command)
                cache = ArtifactCache('c99')
            def compile_step(arguments, phase):
                result = subprocess.run(command + arguments, capture_output=True, text=True, timeout=300)
                if result.returncode:
                    raise NativeCompilationError(phase, 'C Compiler Error', result.stderr, result.returncode)
                return result
            started = time.perf_counter()
            for source, compiled in [(str(source_path), object_path)] + list(source_objects.items()):
                if cache is not None:
                    hit, _ = compile_cached_c(cache, source, compiled, base[len(command):], identity, compile_step)
                    cache_hits['program' if source == str(source_path) else source] = hit
                else:
                    compile_step(base[len(command):] + ['-c', source, '-o', compiled], 'c_compile')
            c_compile_ms = (time.perf_counter() - started) * 1000.0
            linker_inputs = [
                source_objects[library] if library in source_objects else
                library if '/' in library or '\\' in library else '-l' + library
                for library in libraries
            ] + curl_libs
            started = time.perf_counter()
            section_flags = []
            if profile == 'size' and os.name != 'nt':
                section_flags = ['-Wl,-dead_strip', '-Wl,-S'] if sys.platform == 'darwin' else ['-Wl,--gc-sections', '-Wl,-s']
            elif profile in ('dev', 'release') and os.name != 'nt':
                section_flags = ['-Wl,-dead_strip'] if sys.platform == 'darwin' else ['-Wl,--gc-sections']
            link_command = base + [object_path, '-o', output_path] + linker_inputs + native_stack_link_args(command) + section_flags
            result = subprocess.run(link_command, capture_output=True, text=True, timeout=300)
            link_ms = (time.perf_counter() - started) * 1000.0
            if result.returncode != 0:
                raise NativeCompilationError(
                    'link', 'C Linker Error', result.stderr, result.returncode,
                )
        return NativeBuildResult(output_path, c_compile_ms, link_ms, cache_hits, identity)

    @staticmethod
    def _curl_flags():
        """Resolve the platform libcurl development flags only for HTTP programs."""
        config = shutil.which('curl-config')
        if not config:
            raise NativeCompilationError(
                'dependency', 'HTTP Dependency Error',
                'std/http native builds require libcurl development files and curl-config; '
                'install libcurl development files and ensure curl-config is on PATH',
                127,
            )
        try:
            version = subprocess.run(
                [config, '--checkfor', '8.3.0'], capture_output=True, text=True, timeout=10,
            )
            cflags = subprocess.run(
                [config, '--cflags'], capture_output=True, text=True, timeout=10,
            )
            libs = subprocess.run(
                [config, '--libs'], capture_output=True, text=True, timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise NativeCompilationError(
                'dependency', 'HTTP Dependency Error', str(error), 127,
            ) from error
        if version.returncode != 0:
            raise NativeCompilationError(
                'dependency', 'HTTP Dependency Error',
                version.stdout.strip() or version.stderr.strip()
                or 'std/http requires libcurl 8.3.0 or newer',
                version.returncode,
            )
        if cflags.returncode != 0 or libs.returncode != 0:
            stderr = cflags.stderr if cflags.returncode != 0 else libs.stderr
            raise NativeCompilationError(
                'dependency', 'HTTP Dependency Error',
                stderr.strip() or 'curl-config could not provide libcurl compiler flags',
                cflags.returncode or libs.returncode or 127,
            )
        try:
            compiler_flags, linker_flags = shlex.split(cflags.stdout), shlex.split(libs.stdout)
        except ValueError as error:
            raise NativeCompilationError(
                'dependency', 'HTTP Dependency Error',
                'curl-config returned invalid compiler flags', 127,
            ) from error
        if sys.platform == 'darwin' and os.path.realpath(config) == '/usr/bin/curl-config':
            # Apple's curl-config omits its SDK because Apple Clang finds it implicitly.
            # The private compiler requires the same development inputs explicitly.
            try:
                sdk = os.environ.get('SDKROOT')
                if not sdk:
                    sdk = subprocess.run(['/usr/bin/xcrun', '--show-sdk-path'], capture_output=True,
                                         text=True, timeout=10, check=True).stdout.strip()
            except (OSError, subprocess.SubprocessError) as error:
                raise NativeCompilationError('dependency', 'HTTP Dependency Error',
                    'Apple libcurl requires an installed macOS SDK; install its development inputs '
                    'or select a separate libcurl through PATH', 127) from error
            if not (Path(sdk) / 'usr/include/curl/curl.h').is_file():
                raise NativeCompilationError('dependency', 'HTTP Dependency Error',
                                             'The selected macOS SDK has no libcurl headers', 127)
            compiler_flags += ['-isysroot', sdk, '-idirafter', str(Path(sdk) / 'usr/include')]
            linker_flags += ['-L' + str(Path(sdk) / 'usr/lib')]
        if sys.platform.startswith('linux'):
            # System curl-config may omit GCC's implicit host search paths. Zig
            # ships its own libc headers, so append only declared host dependency
            # roots after those headers rather than replacing the private libc.
            multiarch = sysconfig.get_config_var('MULTIARCH')
            include_roots = ([Path('/usr/include') / multiarch] if multiarch else []) + [Path('/usr/include')]
            for directory in include_roots:
                if (directory / 'curl/curl.h').is_file():
                    compiler_flags += ['-idirafter', str(directory)]
                    break
            library_roots = ([Path('/usr/lib') / multiarch, Path('/lib') / multiarch] if multiarch else []) + [Path('/usr/lib'), Path('/lib')]
            for directory in library_roots:
                if (directory / 'libcurl.so').is_file():
                    linker_flags += ['-L' + str(directory)]
                    break
        return compiler_flags, linker_flags

    def emit_compiler(self, compiler_path, file):
        """Use the independent compiler directly, resolving imports beside its input."""
        input_path = os.path.abspath(os.fspath(file))
        input_directory = os.path.dirname(input_path) or os.getcwd()
        with tempfile.TemporaryDirectory(prefix='wysna-selfhost-') as temporary:
            output_path = str(Path(temporary) / 'program.c')
            started = time.perf_counter()
            result = subprocess.run(
                [os.fspath(compiler_path), "--stdlib-root", str(Path(self.repo_root) / "stdlib"),
                 input_path, output_path],
                capture_output=True, text=True, cwd=input_directory, timeout=300,
            )
            codegen_ms = (time.perf_counter() - started) * 1000.0
            if result.returncode != 0:
                raise NativeCompilationError(
                    'selfhost', 'Wysna Compiler Error', result.stderr, result.returncode,
                )
            source = Path(output_path).read_text(encoding='utf-8')
            if source_uses_http_transport(source) and 'WYSNA_HAS_HTTP' not in source:
                include = '#include "runtime/wysna_runtime.h"'
                if include in source:
                    source = source.replace(include, '#define WYSNA_HAS_HTTP 1\n' + include, 1)
                else:
                    source = '#define WYSNA_HAS_HTTP 1\n' + source
        return CompilerEmissionResult(source, codegen_ms)

    def check_compiler(self, compiler_path, file, json_output=False, capability_policy=None):
        """Use the independent selfhost compiler binary to check a source file without emitting code."""
        input_path = os.path.abspath(os.fspath(file))
        input_directory = os.path.dirname(input_path) or os.getcwd()
        flags = ["--check-json" if json_output is True else "--check"]
        if json_output == "json-v1":
            flags.append("--output-format=json-v1")
        if capability_policy is not None:
            mode, caps = capability_policy
            flags.extend([f"--{mode}", ",".join(sorted(caps))])
        started = time.perf_counter()
        result = subprocess.run(
            [os.fspath(compiler_path), "--stdlib-root", str(Path(self.repo_root) / "stdlib"),
             *flags, input_path],
            capture_output=True, text=True, cwd=input_directory, timeout=300,
        )
        check_ms = (time.perf_counter() - started) * 1000.0
        if result.returncode != 0:
            raise NativeCompilationError(
                'selfhost', 'Wysna Compiler Check Error', result.stderr, result.returncode,
                stdout=result.stdout,
            )
        return result.stdout, check_ms

    def format_compiler(self, compiler_path, file, write=False):
        """Format a source file natively via the selfhost compiler binary (--fmt / --fmt-write)."""
        input_path = os.path.abspath(os.fspath(file))
        input_directory = os.path.dirname(input_path) or os.getcwd()
        fmt_flag = "--fmt-write" if write else "--fmt"
        started = time.perf_counter()
        result = subprocess.run(
            [os.fspath(compiler_path), "--stdlib-root", str(Path(self.repo_root) / "stdlib"),
             fmt_flag, input_path],
            capture_output=True, text=True, cwd=input_directory, timeout=300,
        )
        fmt_ms = (time.perf_counter() - started) * 1000.0
        if result.returncode != 0:
            raise NativeCompilationError(
                'selfhost', 'Wysna Compiler Format Error', result.stderr, result.returncode,
            )
        return result.stdout, fmt_ms

