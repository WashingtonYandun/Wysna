# Standard Library

Wysna distributes modules under `std/` imported via canonical paths such as `import "std/text"`.

## Modules Overview

- `std/buffer`: compact mutable byte arrays (`Bytes`) with boundary validation and lifecycle tracking.
  - `buffer.from_text(str) -> Bytes`: create a byte buffer from UTF-8 string data.
  - `buffer.clone(Bytes) -> Bytes ! BufferError`: clone buffer with isolated storage.
  - `buffer.decode_utf8(Bytes) -> str ! DecodeError`: borrow a `Bytes` buffer and validate/decode its UTF-8 payload without closing it (`DecodeError` carries `kind: DecodeErrorKind` — `Unavailable` or `InvalidUtf8` — and `offset: int`, `-1` when unavailable).
  - `Bytes.append(int) -> unit ! BufferError`: append a byte (0–255).
  - `Bytes.get(int) -> int ! BufferError`: access byte by index.
  - `Bytes.size() -> int`: get buffer length in bytes.
  - `Bytes.close() -> int`: release buffer memory explicitly.
- `std/files`: structured block and stream I/O operations returning `FileError`.
  - `files.open(path, mode) -> File ! FileError`: open file with integer mode (`0` read, `1` truncate/write, `2` append, `3` create exclusively and fail if present).
  - `files.create_exclusive(path) -> File ! FileError`: create and open a new file exclusively (`mode = 3`), failing if the path already exists.
  - `File.read(max_bytes) -> Bytes ! FileError`: read up to `max_bytes`.
  - `File.write(Bytes) -> unit ! FileError`: write bytes to file.
  - `File.close() -> int`: close handle and release host descriptor.
- `std/fs`: filesystem operations returning `FsError`.
  - `fs.exists(path) -> bool ! FsError`: check if path exists on the host filesystem.
  - `fs.is_dir(path) -> bool ! FsError` / `fs.is_file(path) -> bool ! FsError`: test whether a path is a directory or regular file (`false` when absent).
  - `fs.list_dir(path) -> list[str] ! FsError`: return direct child entry names sorted lexicographically (excluding `.` and `..`).
  - `fs.size(path) -> int ! FsError`: get file size in bytes.
  - `fs.mkdir(path) -> unit ! FsError`: create a directory.
  - `fs.mkdir_all(path) -> unit ! FsError`: recursively create missing directories.
  - `fs.copy(src, dst) -> int ! FsError`: copy file contents cleanly via buffered reads/writes, returning bytes copied.
  - `fs.temp_dir() -> str`: resolve host temporary directory (`TMPDIR`, `TEMP`, `TMP`, or `"/tmp"`).
  - `fs.walk_dir(path) -> list[str] ! FsError`: sorted recursive traversal of directory entries.
  - `fs.read_lines(path) -> list[str] ! FsError`: read UTF-8 file and split lines cleanly.
  - `fs.remove(path) -> unit ! FsError`: remove a file.
  - `fs.rename(old_path, new_path) -> unit ! FsError`: rename or move a path.
- `std/math`: C99 IEEE-754 mathematical constants and functions with zero host capabilities.
  - Constants & special values: `PI`, `E`, `TAU`, `INF`, `NAN`, `math.inf() -> float`, `math.nan() -> float`.
  - Floating-point & integer helpers: `math.sqrt`, `pow`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `hypot`, `fmod`, `floor`, `ceil`, `round`, `trunc`, `abs`, `abs_int`, `min`, `max`, `min_int`, `max_int`, `clamp`, `clamp_int`, `log`, `log2`, `log10`, `exp`, `is_nan`, `is_inf`, `is_finite`, `to_radians`, `to_degrees`.
- `std/encoding`: pure Wysna Base64, Base64URL, Hex, and RFC 3986 percent-encoding codecs returning `EncodingError`.
  - `encoding.base64_encode(data: list[int]) -> str` / `base64_encode_str(text: str) -> str` / `base64_decode(encoded: str) -> list[int] ! EncodingError` / `base64_decode_str(encoded: str) -> str ! EncodingError`.
  - `encoding.base64url_encode(data: list[int]) -> str` / `base64url_encode_str(text: str) -> str` / `base64url_decode(encoded: str) -> list[int] ! EncodingError` / `base64url_decode_str(encoded: str) -> str ! EncodingError`.
  - `encoding.hex_encode(data: list[int]) -> str` / `hex_encode_str(text: str) -> str` / `hex_decode(encoded: str) -> list[int] ! EncodingError` / `hex_decode_str(encoded: str) -> str ! EncodingError`.
  - `encoding.url_encode(text: str) -> str` / `url_decode(encoded: str) -> str ! EncodingError`.
- `std/rand`: deterministic seeded PRNG (`Rng`) and OS CSPRNG utilities returning `RandError`.
  - `rand.rng(seed: int) -> Rng`: construct deterministic generator with `next_int()`, `int_range(min, max) -> int ! RandError`, `float01() -> float`, `bool_next() -> bool`, `bytes(count) -> list[int] ! RandError`, `choice[T](items) -> T ! RandError`, and `shuffle[T](items) -> list[T]`.
  - `rand.secure_bytes(count) -> list[int] ! RandError`, `rand.secure_int_range(min, max) -> int ! RandError`, `rand.uuid_v4() -> str ! RandError`.
- `std/parse`: recoverable numeric parsing returning `Result` with `ParseError`.
  - `parse.parse_int(text) -> int ! ParseError`: parse 64-bit signed integer with whitespace trimming, optional sign, and overflow checks.
  - `parse.parse_float(text) -> float ! ParseError`: parse IEEE-754 64-bit float with fractional and exponent support.
- `std/result` transforma errores entre capas de una aplicación.
  - `result.map_error(value: T ! E, convert: fn(E) -> F) -> T ! F` conserva el valor exitoso y llama a `convert` solo si recibe `Err`. Importa el módulo con `import "std/result"`.
- `std/json`: bounded JSON parsing and deterministic compact serialization.
  - `json.parse(text) -> Value ! JsonError`: parse one JSON value with defaults of 1,048,576 UTF-8 input bytes, 32 nested arrays/objects, and 100,000 JSON values; error offsets count Unicode scalar values.
  - `json.parse_with_limits(text, max_input_bytes, max_depth, max_nodes) -> Value ! JsonError`: set per-call budgets. Bytes range from 1 to 16,777,216 (the default is 1,048,576); depth and node budgets can be reduced from hard maxima of 32 and 100,000. Invalid budgets return `JsonError` at offset 0.
  - The node budget counts the root and every array, object, and primitive value. Object member names do not count; values from duplicate members count before the last value wins.
  - `json.stringify(value) -> str ! JsonError`: serialize compact JSON with object keys sorted by Unicode scalar value.
  - `Value` supports null, boolean, number, string, array and object values. Numbers preserve their JSON source spelling as `str`, avoiding silent binary64 precision loss.
  - `json.null()`, `boolean(bool)`, `number(str)`, `string(str)`, `array(list[Value])`, `object(dict[str, Value])` — plus typed convenience constructors `from_int(int)`, `from_float(float)`, `from_bool(bool)`, `from_str(str)` and `error(offset, message)` — construct values. `number()` validates its input.
  - `json.is_null()`, `as_bool()`, `as_number()`, `as_string()`, `as_array()`, `as_object()`, `get(val, key)` and `at(val, idx)` inspect values; optional accessors return `none` for a type mismatch or missing index/key.
  - Typed Result extractors `to_str(val)`, `to_bool(val)`, `to_int(val)`, `to_float(val)`, `to_array(val)`, `to_object(val)` and `get_required(val, key)` return `T ! JsonError` (`get_str`, `get_int`, `get_float`, `get_bool` and `get_optional_*` report field paths and expected vs actual types, e.g. `status_code: expected JSON integer, found JSON string`). Dotted keys are bracketed to distinguish them from nested paths. `to_int` returns `JsonError` when a number is out of 64-bit signed integer range.
  - Objects use string keys. Repeated keys during parsing keep the last value. Parsing rejects unpaired UTF-16 surrogates, malformed number syntax, trailing content and inputs beyond the selected budgets.
- `std/text`: string manipulation, Unicode normalization, and query operations.
  - `text.join(parts, separator) -> str`: join string list with separator.
  - `text.pad_left(text, width, fill) -> str`: pad text on the left with fill character.
  - `text.pad_right(text, width, fill) -> str`: pad text on the right with fill string.
  - `text.split_whitespace(text) -> list[str]`: split on ASCII whitespace runs, omitting empty items.
  - `text.strip_prefix(text, prefix) -> str` / `strip_suffix(text, suffix) -> str`: remove matching prefix or suffix.
  - `text.replace_first(text, target, replacement) -> str`: replace only the first occurrence.
  - `text.rfind(haystack, needle) -> int?` / `text.count(haystack, needle) -> int`: search from the end or count non-overlapping matches.
  - `text.lines(text) -> list[str]`: split text by LF or CRLF lines.
  - `text.starts_with(text, prefix) -> bool`: check prefix.
  - `text.ends_with(text, suffix) -> bool`: check suffix.
  - `text.find(haystack, needle) -> int?`: find codepoint offset, returning `none` if absent.
  - `text.contains(haystack, needle) -> bool`: check if string contains substring.
  - `text.split(text, separator) -> list[str]`: split text by delimiter.
  - `text.replace(text, target, replacement) -> str`: replace all occurrences.
  - `text.trim_start(text) -> str`: trim leading ASCII whitespace.
  - `text.trim_end(text) -> str`: trim trailing ASCII whitespace.
  - `text.trim(text) -> str`: trim leading and trailing ASCII whitespace.
  - `text.to_lower(text) -> str`: convert ASCII characters to lowercase.
  - `text.to_upper(text) -> str`: convert ASCII characters to uppercase.
  - `text.repeat(text, count) -> str`: repeat text count times.
  - `text.normalize_nfc(text) -> str` / `normalize_nfd(text) -> str` / `canonical_equal(a, b) -> bool`: UAX #15 canonical Unicode normalization (Unicode 16.0.0) and canonical equivalence checking.
- `std/path`: file path utilities.
  - `path.is_abs(path) -> bool` / `path.is_absolute(path) -> bool`: check whether path is absolute.
  - `path.join(base, child) -> str`: join paths with directory separator `/`.
  - `path.normalize(path) -> str`: normalize separators and collapse `.` / `..` segments cleanly.
  - `path.basename(path) -> str`: extract filename component.
  - `path.dirname(path) -> str`: extract directory component.
  - `path.ext(path) -> str`: extract file extension including leading `.`, or `""` for dotfiles/extensionless paths.
  - `path.stem(path) -> str` / `path.with_ext(path, new_ext) -> str`: extract filename without extension or replace extension.
- `std/collections`: hash-backed sets and generic sequence combinators.
  - `StrSet` (`str_set`, `str_set_from`) & `IntSet` (`int_set`, `int_set_from`): `add`, `remove`, `contains`, `size`, `is_empty`, `clear`, `to_list`, `union`, `intersection`, `difference`.
  - Combinators: `collections.chunk[T]`, `zip[A, B]`, `flatten[T]`, `take[T]`, `drop[T]`, `unique[T]`, `unique_str`, `unique_int`, `frequencies`, `frequencies_int`.
- `std/cli`: declarative command-line argument, option, and subcommand parser.
  - `cli.parser(name, description) -> Parser`: configure `.flag(name, short, help)`, `.option(name, short, default_value, required, help)`, `.subcommand(name, help)`, `.parse(argv) -> ParsedArgs ! CliError`, `.help_text() -> str`.
- `std/regex`: pure Wysna linear-time Thompson NFA regular expression engine returning `RegexError`.
  - `regex.compile(pattern) -> Regex ! RegexError`, `is_match`, `find`, `find_all`, `replace`, `replace_all`, `split`, `escape`. Supports literals, `.`, `^`, `$`, `[a-z]`, `[^...]`, `\d`/`\w`/`\s`, `*`, `+`, `?`, `|`, and `(...)` with zero backtracking ReDoS risk.
- `std/csv`: pure Wysna RFC 4180 CSV parser and serializer.
  - `csv.parse(source) -> list[list[str]] ! CsvError`: parse CSV text supporting quoted fields, `""` escapes, and embedded newlines.
  - `csv.parse_records(source) -> list[dict[str, str]] ! CsvError`: parse rows keyed by header column names, returning `CsvError` on column count mismatches.
  - `csv.stringify(rows) -> str ! CsvError`: serialize rows to CSV text, quoting cells that contain commas, quotes, or newlines.
- `std/io`: text file and stream convenience wrappers.
  - `io.read_text(path) -> str ! IoError`: read full UTF-8 file to string.
  - `io.write_text(path, content) -> unit ! IoError`: write full string to file.
  - `io.read_line() -> Line ! IoError` / `io.read_all() -> str ! IoError` / `io.flush() -> unit ! IoError`: read standard input line/stream (`Line { text: str, eof: bool }`) and flush standard output.
- `std/algorithms`: functional collection algorithms.
  - `algorithms.map[T, R]` `(values, fn(T) -> R) -> list[R]`: transform list elements.
  - `algorithms.filter[T]` `(values, fn(T) -> bool) -> list[T]`: filter list elements satisfying predicate.
  - `algorithms.fold[T, R]` `(values, initial, fn(R, T) -> R) -> R`: fold accumulator over list.
  - `algorithms.reverse[T]` `(values) -> list[T]`: reverse list order.
  - `algorithms.sort[T]` `(values, fn(T, T) -> bool) -> list[T]`: stable merge sort with $O(N \log N)$ complexity.
  - `algorithms.any[T]` `(values, fn(T) -> bool) -> bool`: check if any element satisfies predicate.
  - `algorithms.all[T]` `(values, fn(T) -> bool) -> bool`: check if all elements satisfy predicate.
  - `algorithms.find_first[T]` `(values, fn(T) -> bool) -> T?`: find first element satisfying predicate, returning none if absent.
  - `algorithms.contains[T]` `(values, target: T) -> bool`: check if list contains target element.
  - `algorithms.parallel_map[T, R]` `(values: list[T], transform: fn(T) -> R) -> list[R]`: multi-core index-ordered parallel mapping over worker threads.
  - `algorithms.parallel_filter[T]` `(values: list[T], predicate: fn(T) -> bool) -> list[T]`: multi-core index-ordered parallel filter.
  - `algorithms.parallel_reduce[T]` `(values: list[T], initial: T, reducer: fn(T, T) -> T) -> T`: multi-core tree reduction.
  - `algorithms.parallel_batch[T]` `(values: list[T], batch_size: int) -> list[list[T]]`: split list into chunks for parallel batch processing.
- `std/bytes`: UTF-8 codec and O(1) byte-slice primitives.
  - `bytes.encode(text) -> list[int]`: encode UTF-8 string into byte values (0–255).
  - `bytes.decode(data: list[int]) -> str ! Utf8Error` / `bytes.from_bytes(data: list[int]) -> str ! Utf8Error`: decode validated UTF-8 bytes into string.
  - `bytes.byte_len(text: str) -> int`, `bytes.byte_at(text: str, index: int) -> int`, `bytes.slice_bytes(text: str, start: int, end: int) -> str`: O(1) UTF-8 byte length, byte indexing (0–255), and byte-range slicing on valid codepoint boundaries.
- `std/crypto`: cryptographic hashing, message authentication, and authenticated encryption primitives.
  - `crypto.sha256(text: str) -> str ! CryptoError`: compute SHA-256 digest of UTF-8 string, returning 64-character lowercase hexadecimal string.
  - `crypto.sha256_bytes(data: Bytes) -> Bytes ! CryptoError`: compute raw 32-byte SHA-256 digest of byte buffer.
  - `crypto.hmac_sha256(key: str, message: str) -> str ! CryptoError`: compute HMAC-SHA256 message authentication code as 64-character lowercase hex string.
  - `crypto.hmac_sha256_bytes(key: Bytes, message: Bytes) -> Bytes ! CryptoError`: compute raw 32-byte HMAC-SHA256 digest.
  - `crypto.bytes_to_hex(data: Bytes) -> str`: encode binary bytes into lowercase hexadecimal string.
  - `crypto.aead_seal(key, nonce, plaintext, aad) -> Bytes ! CryptoError` / `aead_open(key, nonce, ciphertext_with_tag, aad) -> Bytes ! CryptoError`: RFC 8439 ChaCha20-Poly1305 authenticated encryption/decryption with CSPRNG helpers `generate_key()` and `generate_nonce()`.
- `std/environment`: runner arguments, working directory, and environment lookup.
  - `environment.arguments() -> list[str]`: return the runner-defined argument vector; interpreted file and project runs use `"wysna"` at index zero.
  - `environment.get(name) -> str?`: read an environment variable, preserving the difference between an absent value and an empty string.
  - `environment.has(name) -> bool` / `get_or(name, default) -> str` / `current_directory() -> str ! FsError`: convenience environment probes and working directory lookup.
- `std/time`: host wall-clock, monotonic timer, sleep, and ISO-8601 calendar math.
  - `time.unix_seconds() -> int`, `now_ms() -> int`, `monotonic_ms() -> int`, `elapsed_ms(start) -> int`, `sleep(ms) -> unit`, `from_unix_ms(ms) -> DateTime`, `to_unix_ms(dt) -> int`, `format_iso8601(dt) -> str`, `parse_iso8601(text) -> DateTime ! ParseError`.
- `std/async`: structured concurrent tasks (`Task[T]`), background OS-thread execution, timers, and polling combinators.
  - [CPU task groups](WORKER_SAFETY.md#cpu-task-groups): `run_group`, `group_cancelled`, and `cancel_group`.
  - `async.ready`, `failed`, `sleep_ms(ms) -> Task[int]`, and `spawn` (parameterized `Task[T]` constructors taking `T`, `Error`, or `fn() -> T`): create immediate, timer, or real background OS-thread tasks (`pthread` / `CreateThread` / Python pool).
  - `async.poll_events(timeout_ms) -> int`, `is_ready(task) -> bool`, `wait(task) -> T ! str`, `all(tasks) -> list[T] ! str`, `race(tasks) -> T ! str`: multiplex, await, and race tasks safely with automatic result hydration and exit cleanup.
- `std/process`: bounded child-process execution.
  - `process.run(executable, arguments, timeout_ms) -> int ! ProcessError`: invoke an executable directly with an argument vector and no implicit shell. Child stdout/stderr inherit the parent streams. The timeout is 1–600,000 ms; at most 256 arguments are accepted, each up to 1 MiB, with a 16 MiB total encoded-argument limit.
  - `process.capture(executable, arguments, timeout_ms, max_output_bytes) -> ProcessOutput ! ProcessError`: execute directly without a shell and capture bounded UTF-8 stdout/stderr (`ProcessOutput { status: int, stdout: str, stderr: str }`) up to `max_output_bytes` (`1..16777216`) per stream.
- `std/http`: synchronous HTTP and HTTPS client for bounded JSON API calls.
  - `http.make_header(name, value) -> Header` constructs a request header.
  - `http.request(url, method, headers, body, timeout_ms, max_response_bytes) -> Response ! HttpError`: issue one request using `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, or `HEAD`. `GET` and `HEAD` reject request bodies.
  - `http.get(url) -> Response ! HttpError`: issue a GET with a 30-second total timeout and 1 MiB response limit.
  - `http.batch_get(urls: list[str]) -> list[BatchItemResult]` / `http.batch_get_all(urls: list[str]) -> list[Response] ! HttpError`: dispatch parallel HTTP GET requests across a bounded worker pool while preserving input URL ordering.
  - `http.post_json(url, headers, payload) -> Response ! HttpError | JsonError`: serialize one JSON value and send it as `application/json`.
  - `http.header(response, name) -> str?`, `http.response_text(response) -> str ! HttpError`, and `http.response_json(response) -> json.Value ! HttpError | JsonError` inspect a response.
  - `Response` preserves the HTTP status, response headers and owned `buffer.Bytes` body. Close `response.body` when it is no longer needed. Statuses such as 401, 429, 302 and 503 are responses, not transport errors.
  - The host enforces an 8 KiB URL limit, 32 KiB and 100 fields for request/response headers, 1 MiB request and response body limits, a 30-second total timeout, and a 5-second maximum connection timeout. A call may lower its timeout and response-body limit.
  - TLS certificate and hostname checks are enabled. Redirects and retries are disabled; a 3xx response is returned as-is. Secrets can be passed in request headers and are never logged by this API. URLs must be ASCII with non-ASCII components percent-encoded; header names and values must be ASCII.
  - The interpreter requires the optional `http` install extra (`pip install 'wysna[http]'`) and libcurl 8.3.0 or newer through PycURL. Native builds require libcurl 8.3.0 or newer, development files and `curl-config`; generated programs link libcurl. `std/http` is unavailable for `wasi-command` and does not sandbox network access. Streaming and an HTTP server are not included.
  - See [`examples/basics/http_json_client.wysna`](../examples/basics/http_json_client.wysna) for a JSON endpoint example. It reads its endpoint and optional bearer token from `WYSNA_AI_ENDPOINT` and `WYSNA_AI_TOKEN`.
- `std/test`: typed assertions for project test entries.
  - `test.expect(condition, message)`, `expect_equal_int(actual, expected, message)`, and `expect_equal_text(actual, expected, message)` terminate the test process when an assertion fails.

## External Resources & Scopes

`std/resources` exports `Resource`, `ResourceError`, `error(message)`, `acquire(handle, dispose)` and `scope[T, E]`.
- `acquire(handle, dispose) -> Resource ! ResourceError` claims an opaque native handle and a disposal callback; duplicate ownership is rejected.
- `borrow()` returns `opaque ! ResourceError` and rejects access after close.
- `close()` provides idempotent destruction.
- `scope(resource, body)` ensures the resource is disposed upon block completion (success or error), returning `(T ! E, close_status)`.

## Standard resource lifetime and errors

`Bytes` and `File` retain trusted host owners. Aliases share identity; losing the last
owner closes the host entry automatically. `Bytes.borrow()` returns a checked,
non-owning ID and does not prolong lifetime. A stale ID fails validation. Explicit
`close() -> int` consumes the host entry once, returns 0 on success and -1 on IO
failure; repeated close returns 0. Closing one alias closes all aliases. A fallback
close at last release is best effort; call close explicitly to observe flush errors.
No arbitrary Wysna finalizer runs during release. Strong ARC cycles are not collected.
Raw FFI `opaque` pointers and `resources.Resource` disposal callbacks still require
explicit close or `resources.scope`; they do not acquire automatic user finalizers.
Scope helpers close after success or a returned error; panic/exit/cancellation is
not a language-level unwinding guarantee.

`FileError` and `FsError` have `operation: str`, `path: str`, `code: int`, and
`domain: int`. Failure codes are positive platform codes: domain 1 is errno,
domain 2 is Win32. Capture occurs before cleanup. File.read accepts 1..16777216
bytes; EOF returns an empty owned Bytes. A closed handle and an invalid read bound
return recoverable errors. File.write checks both short writes and fflush failures;
flush does not guarantee durable storage. Rename replaces a destination according
to host rules and rejects cross-volume copy fallback; it is not a durability promise.

`ProcessError` contains `operation`, `code`, and `domain`. `process.run` never
implicitly invokes a shell; callers that need a shell must name it as the executable
and pass the script as a normal argument. Child output is inherited instead of
captured, and the process runner enforces a per-invocation timeout.

The internal diagnostic ABI exposes `wysna_host_active_handles()` and
`wysna_host_active_bytes()` for persistent workload tests. Handles include buffers,
files and raw resource claims. Bytes measure reserved buffer capacity in C and
payload bytes in the reference engine; neither metric is process RSS.
