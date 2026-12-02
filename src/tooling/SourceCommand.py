"""Source-command orchestration over CompilerService and NativeToolchain."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Optional
from lexer.Lexer import Lexer
from runtime.ExecutionContext import ExecutionContext
from runtime.Values import WysnaUnit
from formatter.Formatter import Formatter
from compiler.CompilerService import CompilerService
from compiler.NativeToolchain import NativeCompilationError, NativeToolchain
from error.Error import WysnaError
from tooling.DiagnosticRender import render_diagnostic
from tooling.ToolResult import (
    artifact_file,
    artifact_inline,
    diagnostic_from_error,
    diagnostic_record,
    tool_result,
    write_tool_result,
)
from common.Platform import peak_rss_kb
from common.Paths import get_repo_root
from compiler.Bootstrap import ensure_selfhost_compiler_binary
from tooling.RunReport import _ApplicationExit, _set_run_report


def _bounded_tool_output(value: str, limit: int = 8192) -> str:
    """Keep subprocess diagnostics useful without embedding unbounded output."""
    if len(value) <= limit:
        return value
    suffix = "\n[tool output truncated]"
    return value[:limit - len(suffix)] + suffix



def _write_json_v1(command, status, exit_code, *, errors=(), source_by_file=None,
                   extra_diagnostics=(), artifacts=(), target=None, safety_facts=None):
    diagnostics = list(extra_diagnostics)
    span_cache = {}
    for error in errors:
        nested = getattr(error, "diagnostics", (error,))
        diagnostics.extend(diagnostic_from_error(item, source_by_file, span_cache=span_cache)
                           for item in nested)
    write_tool_result(
        tool_result(command, status, exit_code, diagnostics=diagnostics,
                    artifacts=artifacts, target=target, safety_facts=safety_facts),
        sys.stdout,
    )



def _native_diagnostics(output, detail, filename):
    """Preserve native diagnostic codes, source spans and suggested fixes."""
    try:
        payload = json.loads(output)
    except ValueError:
        payload = None
    if isinstance(payload, dict) and isinstance(payload.get("diagnostics"), list):
        return payload["diagnostics"]
    return [diagnostic_record("W5004", "toolchain", detail or "Native compiler emitted no diagnostics",
                              filename=filename)]


def _warning_records(cycle_warnings, lint_warnings, file_name, sources):
    """Protocol records for non-blocking findings of a successful check."""
    records = []
    span_cache = {}
    for warning in lint_warnings:
        records.append(diagnostic_from_error(warning, sources, span_cache=span_cache))
    for cycle in cycle_warnings:
        record = diagnostic_record("W6002", "lint", cycle["message"], severity="warning",
                                   filename=file_name)
        record["data"] = {"kind": "reference_cycle", "classes": cycle["classes"],
                          "help": cycle["advisory"]}
        records.append(record)
    return records


def _sources_for_diagnostics(file_name, source_code, service=None):
    sources = {
        file_name: source_code,
        os.path.abspath(file_name): source_code,
        os.path.realpath(file_name): source_code,
    }
    if service is not None:
        sources.update(service.source_texts())
    return sources


def _print_human_diagnostics(error, sources, span_cache=None):
    for diagnostic in getattr(error, "diagnostics", (error,)):
        if diagnostic.stage == "runtime":
            # Runtime failures keep their one-line header and add no excerpt.
            text = render_diagnostic(diagnostic, {})
        else:
            text = render_diagnostic(diagnostic, sources, span_cache=span_cache)
        print(text, file=sys.stderr)



def run_pipeline(
    source_code: str,
    file_name: str = "<stdin>",
    check_only: bool = False,
    show_tokens: bool = False,
    show_ast: bool = False,
    json_diagnostics: bool = False,
    fmt_only: bool = False,
    fmt_write: bool = False,
    emit_c_path: Optional[str] = None,
    build_bin_path: Optional[str] = None,
    backend: str = "c99",
    engine: str = "seed",
    sanitize: bool = False,
    show_stats: bool = False,
    link_libraries=(),
    show_mir: bool = False,
    execution_context: Optional[ExecutionContext] = None,
    json_v1: bool = False,
    tool_command: Optional[str] = None,
    report_state=None,
    project_root=None,
    project_resolver=None,
    emit_llvm_path=None,
    optimization_profile=None,
    run_timeout_ms=None,
    capability_policy=None,
    sandbox: bool = False,
    max_steps: Optional[int] = None,
    max_heap_bytes: Optional[int] = None,
    record_trace_path: Optional[str] = None,
    replay_trace_path: Optional[str] = None,
    warn_cycles: bool = False,
    line_directives: bool = False,
) -> int:
    if tool_command is None:
        if check_only:
            tool_command = "check"
        elif fmt_only:
            tool_command = "fmt"
        elif emit_llvm_path is not None:
            tool_command = "emit-llvm"
        elif emit_c_path is not None:
            tool_command = "emit-c"
        elif build_bin_path is not None:
            tool_command = "build"
        else:
            tool_command = "run"
    try:
        if engine not in ("seed", "compiler"):
            raise WysnaError("--engine must be seed or compiler", code="W5002", stage="options")
        if backend in ("llvm", "llvm-experimental"):
            backend = "llvm-experimental"
        if backend not in ("c99", "llvm-experimental"):
            raise WysnaError("--backend must be c99, llvm, or llvm-experimental", code="W5002", stage="options")
        if backend == "llvm-experimental":
            if (engine != "seed" or show_tokens or show_ast or show_mir
                    or fmt_only or fmt_write or emit_c_path is not None
                    or json_diagnostics
                    or tool_command not in ("run", "check", "emit-llvm", "build")):
                raise WysnaError("Unsupported option for llvm-experimental", code="W5002", stage="options")
        elif emit_llvm_path is not None or run_timeout_ms is not None or (optimization_profile is not None and build_bin_path is None):
            raise WysnaError("LLVM options require llvm-experimental", code="W5002", stage="options")
        if capability_policy is not None and link_libraries:
            raise WysnaError("--link-lib cannot be combined with a capability policy",
                             code="W5002", stage="options")
        if sandbox:
            if (engine != "seed" or check_only or fmt_only or show_tokens
                    or show_ast or show_mir or emit_llvm_path is not None):
                raise WysnaError("--sandbox is supported only by run, build, and emit-c on the Seed engine",
                                 code="W5002", stage="options")
            if capability_policy is None:
                from tooling.CapabilityPolicy import DEFAULT_SANDBOX_CAPABILITIES
                capability_policy = ("allow", DEFAULT_SANDBOX_CAPABILITIES)
        elif capability_policy is not None and not check_only and (
                backend != "c99" or engine != "seed"
                or fmt_only or show_tokens or show_ast or show_mir
                or emit_c_path is not None or build_bin_path is not None
                or emit_llvm_path is not None):
            raise WysnaError("Capability policy applies only to interpreted run and check",
                             code="W5002", stage="options")

        compiler_direct = engine == "compiler"
        if engine == "compiler" and (
                file_name == "<stdin>" or show_tokens
                or show_ast or show_mir or emit_llvm_path is not None
                or (capability_policy is not None and not check_only)):
            raise WysnaError(
                "The compiler engine supports check, fmt, run, emit-c, and build; "
                "AST and token inspection require the Seed engine",
                code="W5002", stage="options")

        import time
        from tooling.SafetyFacts import collect_safety_facts, unchecked_safety_facts

        t_start = time.perf_counter()
        lex_ms = parse_ms = check_ms = 0.0
        ast = None
        checked = None
        check_safety_facts = unchecked_safety_facts(policy=capability_policy) if check_only else None

        if engine == "compiler" and check_only:
            repo_root = get_repo_root()
            selfhost_bin = ensure_selfhost_compiler_binary(repo_root)
            toolchain = NativeToolchain(repo_root)
            try:
                out, check_ms = toolchain.check_compiler(
                    selfhost_bin, file_name, json_output="json-v1" if json_v1 else json_diagnostics,
                    capability_policy=capability_policy,
                )
            except NativeCompilationError as exc:
                if json_v1:
                    try:
                        parsed_envelope = json.loads(exc.stdout)
                    except ValueError:
                        parsed_envelope = None
                    if isinstance(parsed_envelope, dict) and parsed_envelope.get("schema_version") == "wysna.tool-result/1":
                        write_tool_result(parsed_envelope, sys.stdout)
                        return 1
                    diagnostics = _native_diagnostics(exc.stdout, exc.stderr.strip(), file_name)
                    _write_json_v1(tool_command, "diagnostic_error", 1, extra_diagnostics=diagnostics,
                                   safety_facts=check_safety_facts)
                    return 1
                print(exc.stderr.strip() or str(exc), file=sys.stderr)
                return 1
            if json_v1:
                write_tool_result(json.loads(out), sys.stdout)
                return 0
            if json_diagnostics:
                print(out.strip())
                return 0
            if show_stats:
                stat_obj = {
                    "status": "ok",
                    "file": file_name,
                    "engine": "compiler",
                    "timing_ms": {
                        "check": round(check_ms, 2),
                        "total": round((time.perf_counter() - t_start) * 1000.0, 2),
                    },
                }
                print(json.dumps(stat_obj, indent=2))
                return 0
            print(out.strip() if out.strip() else f"[Wysna Compiler] Checked {file_name}")
            return 0

        if engine == "compiler" and fmt_only:
            repo_root = get_repo_root()
            selfhost_bin = ensure_selfhost_compiler_binary(repo_root)
            toolchain = NativeToolchain(repo_root)
            try:
                toolchain.check_compiler(selfhost_bin, file_name, json_output="json-v1" if json_v1 else False)
            except NativeCompilationError as exc:
                if json_v1:
                    diagnostics = _native_diagnostics(exc.stdout, exc.stderr.strip(), file_name)
                    _write_json_v1(tool_command, "diagnostic_error", 1, extra_diagnostics=diagnostics)
                    return 1
                print(exc.stderr.strip() or str(exc), file=sys.stderr)
                return 1
            service = CompilerService(project_root=project_root, project_resolver=project_resolver)
            parsed = service.parse(source_code, file_name, recover=False)
            formatted = Formatter().format(parsed.program)
            if fmt_write and file_name != "<stdin>":
                with open(file_name, "w", encoding="utf-8") as f:
                    f.write(formatted)
                if json_v1:
                    artifact = artifact_file("formatted_source", "text/x-wysna", file_name)
                else:
                    print(f"Formatted {file_name}")
            else:
                if json_v1:
                    artifact = artifact_inline("formatted_source", "text/x-wysna", formatted)
                else:
                    print(formatted, end="")
            if json_v1:
                _write_json_v1(
                    tool_command,
                    "ok",
                    0,
                    artifacts=[artifact],
                    target={"profile": "wysna-source", "triple": None},
                )
            return 0

        if engine == "compiler" and emit_c_path is None and build_bin_path is None:
            repo_root = get_repo_root()
            toolchain = NativeToolchain(repo_root)
            selfhost_bin = ensure_selfhost_compiler_binary(repo_root)
            with tempfile.TemporaryDirectory(prefix="wysna-native-run-") as tmpdir:
                tmp_bin = str(Path(tmpdir) / "program_bin")
                emission = toolchain.emit_compiler(selfhost_bin, file_name)
                built = toolchain.build(emission.source, tmp_bin, sanitize=sanitize, link_libraries=link_libraries, profile=optimization_profile)
                prog_args = list(execution_context.argv[1:]) if execution_context and execution_context.argv else []
                run_res = subprocess.run([built.output_path] + prog_args, cwd=os.getcwd())
                return run_res.returncode


        if show_tokens:
            tokens = Lexer(source_code, file=file_name).tokenize()
            for t in tokens:
                print(f"  {t}")
            if not show_ast and not check_only and emit_c_path is None and build_bin_path is None:
                return 0

        if not compiler_direct:
            service = CompilerService(project_root=project_root,
                                      project_resolver=project_resolver)
            parsed = service.parse(source_code, file_name, recover=check_only)
            ast = parsed.program if show_ast or fmt_only else None
            lex_ms, parse_ms = parsed.timing_ms['lex'], parsed.timing_ms['parse']
        if show_ast:
            print(json.dumps(ast.to_dict(), indent=2))
            if not check_only and emit_c_path is None and build_bin_path is None:
                return 0

        if fmt_only:
            formatted = Formatter().format(ast)
            if fmt_write and file_name != "<stdin>":
                with open(file_name, "w", encoding="utf-8") as f:
                    f.write(formatted)
                if json_v1:
                    artifact = artifact_file("formatted_source", "text/x-wysna", file_name)
            else:
                if json_v1:
                    artifact = artifact_inline("formatted_source", "text/x-wysna", formatted)
                else:
                    print(formatted, end="")
            if json_v1:
                _write_json_v1(
                    tool_command,
                    "ok",
                    0,
                    artifacts=[artifact],
                    target={"profile": "wysna-source", "triple": None},
                )
            return 0

        if not compiler_direct:
            # 3. Static Type Checking
            t_check0 = time.perf_counter()
            checked = service.check_parsed(parsed)
            check_ms = (time.perf_counter() - t_check0) * 1000.0

        if backend == "llvm-experimental":
            from tooling.LlvmCommand import run_llvm_command
            return run_llvm_command(service, checked, tool_command, emit_llvm_path,
                                    build_bin_path, optimization_profile or "dev", json_v1, show_stats,
                                    link_libraries=link_libraries, sanitize=sanitize,
                                    execution_context=execution_context, run_timeout_ms=run_timeout_ms,
                                    report_state=report_state)

        if show_mir:
            from mir.Nodes import dump
            print(dump(service.lower_mir(checked)), end="")
            return 0

        cycle_warnings = []
        lint_warnings = []
        if warn_cycles or check_only:
            cycle_reports = service.analyze_reference_cycles(checked)
            for adv in cycle_reports:
                chain = " -> ".join(adv["classes"]) + f" -> {adv['classes'][0]}"
                msg = f"strong reference cycle detected in nominal classes: {chain}"
                cycle_warnings.append({"message": msg, "advisory": adv["advisory"], "classes": adv["classes"]})
                print(f"warning[W-ARC]: {msg}", file=sys.stderr)
                print(f"  advisory: {adv['advisory']}", file=sys.stderr)
        if check_only:
            lint_warnings = service.lint_syntax_warnings(checked, file_name)
            lint_sources = _sources_for_diagnostics(file_name, source_code, service)
            for warning in lint_warnings:
                print("warning" + render_diagnostic(warning, lint_sources, span_cache={}),
                      file=sys.stderr)
            check_safety_facts = collect_safety_facts(
                service, checked, arc_cycles=len(cycle_warnings), policy=capability_policy,
            )

        if capability_policy is not None:
            from tooling.CapabilityPolicy import (
                enforce_capability_policy,
                enforce_resolved_capability_policy,
            )
            report, bindings = service.explain_with_foreign_bindings(checked)
            if sandbox or check_only:
                enforce_resolved_capability_policy(
                    report, capability_policy[0], capability_policy[1], file_name,
                    untrusted_bindings=bindings,
                )
            else:
                enforce_capability_policy(
                    report, capability_policy[0], capability_policy[1], file_name,
                    untrusted_bindings=bindings,
                )

        if check_only:
            if json_v1:
                warning_records = _warning_records(cycle_warnings, lint_warnings, file_name,
                                                   _sources_for_diagnostics(file_name, source_code, service))
                _write_json_v1(tool_command, "ok", 0, extra_diagnostics=warning_records,
                               safety_facts=check_safety_facts)
                return 0
            if show_stats:
                stat_obj = {
                    "status": "ok",
                    "file": file_name,
                    "telemetry": {
                        "monomorphization": dict(checked.telemetry),
                        "timing_ms": {
                            "lex": round(lex_ms, 2),
                            "parse": round(parse_ms, 2),
                            "check": round(check_ms, 2),
                            "total": round((time.perf_counter() - t_start) * 1000.0, 2),
                        },
                        "peak_rss_kb": peak_rss_kb(),
                    }
                }
                if cycle_warnings:
                    stat_obj["warnings"] = cycle_warnings
                print(json.dumps(stat_obj, indent=2))
            elif json_diagnostics:
                diag_obj = {"status": "ok", "file": file_name, "diagnostics": []}
                if cycle_warnings:
                    diag_obj["warnings"] = cycle_warnings
                print(json.dumps(diag_obj, indent=2))
            else:
                print(f"[OK] Check passed for {file_name}")
            return 0

        # 4. C99 Code Generation / Native Build
        if emit_c_path is not None or build_bin_path is not None:
            repo_root = get_repo_root()
            toolchain = NativeToolchain(repo_root)
            codegen_telemetry = None
            phase_ms = {}
            hir_ms = None
            if engine == "compiler" and file_name != "<stdin>":
                selfhost_bin = ensure_selfhost_compiler_binary(repo_root)
                emission = toolchain.emit_compiler(selfhost_bin, file_name)
                c_code, codegen_ms = emission.source, emission.codegen_ms
            else:
                emission = service.emit_c(checked, line_directives=line_directives)
                c_code = emission.source
                if sandbox and capability_policy is not None:
                    from tooling.CapabilityPolicy import generate_c_capability_guards
                    c_code = generate_c_capability_guards(capability_policy[0], capability_policy[1]) + c_code
                quota_defs = []
                if max_steps is not None:
                    quota_defs.append(f"#define WYSNA_DEFAULT_MAX_STEPS {max_steps}LL")
                if max_heap_bytes is not None:
                    quota_defs.append(f"#define WYSNA_DEFAULT_MAX_HEAP_BYTES {max_heap_bytes}LL")
                if quota_defs:
                    c_code = "\n".join(quota_defs) + "\n" + c_code
                codegen_telemetry = dict(emission.telemetry)
                phase_ms = emission.timing_ms
                hir_ms = phase_ms.get("hir")
                codegen_ms = emission.timing_ms["codegen"]

            c_compile_ms = link_ms = 0.0
            def report_codegen_stats():
                if not show_stats:
                    return
                stat_obj = {
                    "status": "ok",
                    "file": file_name,
                    "backend": "c99",
                    "implementation": engine,
                    "optimization": optimization_profile or "release",
                    "telemetry": {
                        "monomorphization": dict(checked.telemetry) if checked is not None else None,
                        "codegen": codegen_telemetry,
                        "timing_ms": {
                            "lex": round(lex_ms, 2),
                            "parse": round(parse_ms, 2),
                            "check": round(check_ms, 2),
                            "hir": round(hir_ms, 2) if hir_ms is not None else None,
                            "codegen": round(codegen_ms, 2),
                            "mir": round(phase_ms.get('mir', 0), 2),
                            "c_emit": round(phase_ms.get('c_emit', 0), 2),
                            "c_compile": round(c_compile_ms, 2),
                            "link": round(link_ms, 2),
                            "total": round((time.perf_counter() - t_start) * 1000.0, 2),
                        },
                        "peak_rss_kb": peak_rss_kb(),
                    }
                }
                print(json.dumps(stat_obj, indent=2), file=sys.stderr)

            if emit_c_path is not None:
                with open(emit_c_path, "w", encoding="utf-8") as f:
                    f.write(c_code)
                if build_bin_path is None:
                    if json_v1:
                        artifact = artifact_file("c_source", "text/x-c", emit_c_path)
                        _write_json_v1(
                            tool_command,
                            "ok",
                            0,
                            artifacts=[artifact],
                            target={"profile": "c99-source", "triple": None},
                        )
                    report_codegen_stats()
                    return 0

            if build_bin_path is not None:
                built = toolchain.build(c_code, build_bin_path, sanitize=sanitize,
                                        link_libraries=link_libraries, profile=optimization_profile)
                c_compile_ms, link_ms = built.c_compile_ms, built.link_ms
                if json_v1:
                    artifact = artifact_file(
                        "native_executable", "application/octet-stream", built.output_path,
                    )
                    _write_json_v1(
                        tool_command,
                        "ok",
                        0,
                        artifacts=[artifact],
                        target={"profile": "native-cli", "triple": None},
                    )
                report_codegen_stats()
                return 0

        # 5. Runtime Interpretation
        if (max_steps is not None or max_heap_bytes is not None
                or record_trace_path is not None or replay_trace_path is not None):
            from dataclasses import replace
            from runtime.EffectTrace import EffectTrace
            ctx = execution_context or ExecutionContext.from_process()
            trace_obj = ctx.effect_trace
            if replay_trace_path is not None:
                trace_obj = EffectTrace.replayer(replay_trace_path)
            elif record_trace_path is not None:
                trace_obj = EffectTrace.recorder(record_trace_path)
            execution_context = replace(
                ctx,
                max_steps=max_steps if max_steps is not None else ctx.max_steps,
                max_heap_bytes=max_heap_bytes if max_heap_bytes is not None else ctx.max_heap_bytes,
                effect_trace=trace_obj,
            )
        if show_stats:
            print(json.dumps({
                "status": "ok",
                "file": file_name,
                "telemetry": {
                    "monomorphization": dict(checked.telemetry),
                    "timing_ms": {
                        "lex": round(lex_ms, 2),
                        "parse": round(parse_ms, 2),
                        "check": round(check_ms, 2),
                        "total": round((time.perf_counter() - t_start) * 1000.0, 2),
                    },
                    "peak_rss_kb": peak_rss_kb(),
                }
            }, indent=2), file=sys.stderr)
        res = service.interpret(checked, foreign_libraries=link_libraries,
                                execution_context=execution_context, process_entrypoint=file_name != "<stdin>")

        if not isinstance(res, WysnaUnit) and file_name == "<stdin>":
            print(res)

        if report_state is not None:
            _set_run_report(
                report_state,
                "ok",
                0,
                0,
                execution={"kind": "application_exit", "exit_code": 0, "signal": None},
            )

        return 0

    except _ApplicationExit as termination:
        code = termination.code
        if report_state is None:
            raise SystemExit(code)
        if not 0 <= code <= 255:
            diagnostic = diagnostic_record(
                "W5002", "execution",
                "Application exit code is outside the portable range 0..255.",
                filename=file_name,
            )
            _set_run_report(
                report_state,
                "execution_error",
                5,
                5,
                execution={
                    "kind": "application_exit",
                    "exit_code": code,
                    "signal": None,
                    "data": {"portable_range": [0, 255]},
                },
                diagnostics=[diagnostic],
            )
            return 5
        _set_run_report(
            report_state,
            "ok",
            0,
            code,
            execution={"kind": "application_exit", "exit_code": code, "signal": None},
        )
        return code

    except NativeCompilationError as err:
        if report_state is not None:
            diagnostic = diagnostic_record(
                "W5001", "toolchain",
                _bounded_tool_output(f"{err.phase} failed: {err.stderr}"),
                filename=file_name,
            )
            _set_run_report(report_state, "toolchain_error", 3, 3,
                            diagnostics=[diagnostic])
            print(f"[{err.label}]\n{err.stderr}", file=sys.stderr)
            return 3
        if json_v1:
            diagnostic = diagnostic_record(
                "W5001", "toolchain",
                _bounded_tool_output(f"{err.phase} failed: {err.stderr}"),
                filename=file_name,
            )
            _write_json_v1(tool_command, "toolchain_error", 3,
                           extra_diagnostics=[diagnostic])
            return 3
        print(f"[{err.label}]\n{err.stderr}", file=sys.stderr)
        return 1
    except WysnaError as err:
        if report_state is not None:
            span_cache = {}
            source_by_file = _sources_for_diagnostics(
                file_name, source_code, locals().get("service"))
            diagnostics = [
                diagnostic_from_error(item, source_by_file, span_cache=span_cache)
                for item in getattr(err, "diagnostics", (err,))
            ]
            _set_run_report(report_state, "diagnostic_error", 1, 1,
                            diagnostics=diagnostics)
            _print_human_diagnostics(err, source_by_file, span_cache=span_cache)
            return 1
        if json_v1:
            _write_json_v1(
                tool_command, "diagnostic_error", 1, errors=[err],
                source_by_file=_sources_for_diagnostics(
                    file_name, source_code, locals().get("service")),
                safety_facts=locals().get("check_safety_facts") if tool_command == "check" else None,
            )
            return 1
        if json_diagnostics:
            print(json.dumps(err.to_dict(), indent=2))
        else:
            source_by_file = _sources_for_diagnostics(file_name, source_code, locals().get("service"))
            _print_human_diagnostics(err, source_by_file, span_cache={})
        return 1
    except OSError as exc:
        message = f"Unable to access a requested file: {exc}"
        diagnostic = diagnostic_record("W5004", "filesystem", message, filename=file_name)
        if report_state is not None:
            _set_run_report(report_state, "toolchain_error", 3, 3, diagnostics=[diagnostic])
        elif json_v1:
            _write_json_v1(tool_command, "toolchain_error", 3, extra_diagnostics=[diagnostic])
            return 3
        error = WysnaError(message, file=file_name, code="W5004", stage="filesystem")
        if json_diagnostics and report_state is None:
            print(json.dumps(error.to_dict(), indent=2))
        else:
            print(render_diagnostic(error, {}), file=sys.stderr)
        return 3
    except Exception as exc:
        if report_state is not None:
            diagnostic = diagnostic_record(
                "W9999", "internal", str(exc), filename=file_name,
            )
            _set_run_report(report_state, "internal_error", 4, 4,
                            diagnostics=[diagnostic])
            print(f"[Internal Error] {exc}", file=sys.stderr)
            return 4
        if json_v1:
            diagnostic = diagnostic_record(
                "W9999", "internal", str(exc), filename=file_name,
            )
            _write_json_v1(tool_command, "internal_error", 4,
                           extra_diagnostics=[diagnostic])
            return 4
        if json_diagnostics:
            err_dict = {
                "code": "W9999",
                "severity": "error",
                "stage": "internal",
                "message": str(exc),
                "file": file_name,
                "line": 1,
                "column": 1,
                "span": {
                    "file": file_name,
                    "line": 1,
                    "column": 1,
                },
            }
            print(json.dumps(err_dict, indent=2))
        else:
            print(f"[Internal Error] {exc}", file=sys.stderr)
        return 1
