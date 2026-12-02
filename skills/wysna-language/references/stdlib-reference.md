# Wysna 1.1 Standard Library Reference (26 Modules)

Import standard modules with `import "std/<name>"` or selectively via `from "std/<name>" use { ... }`.

| Module | Purpose | Key Types & Functions | Target Notes |
| :--- | :--- | :--- | :--- |
| `std/algorithms` | Functional & parallel sequence ops | `map`, `filter`, `fold`, `reverse`, `sort`, `any`, `all`, `find_first`, `contains`, `parallel_map`, `parallel_filter`, `parallel_reduce`, `parallel_batch` | Parallel ops require closed callbacks (`W2014`/`W2015`) |
| `std/async` | Structured tasks & OS threads | `Task[T]`, `ready`, `failed`, `sleep_ms`, `spawn`, `poll_events`, `is_ready`, `wait`, `all`, `race`, `run_group`, `group_cancelled`, `cancel_group` | Native/Seed OS threads; WASI single-threaded limits apply |
| `std/buffer` | Mutable host byte buffers | `Bytes`, `from_text`, `clone`, `decode_utf8`, `Bytes.append`, `get`, `size`, `close` | Host handle; ARC auto-closes on last release |
| `std/bytes` | UTF-8 codecs & O(1) byte slices | `encode`, `decode`, `from_bytes`, `byte_len`, `byte_at`, `slice_bytes`, `Utf8Error` | Pure UTF-8 helpers |
| `std/cli` | Declarative CLI & subcommands | `parser(name, desc)`, `ParsedArgs`, `CliError`, `.flag`, `.option`, `.subcommand`, `.parse`, `.help_text` | Pure Wysna |
| `std/collections` | Sets & sequence combinators | `StrSet`, `str_set`, `str_set_from`, `IntSet`, `int_set`, `int_set_from`, `chunk`, `zip`, `flatten`, `take`, `drop`, `unique`, `unique_str`, `unique_int`, `frequencies`, `frequencies_int` | Hash-backed sets |
| `std/crypto` | Hashing, HMAC & ChaCha20-Poly1305 | `sha256`, `sha256_bytes`, `hmac_sha256`, `hmac_sha256_bytes`, `bytes_to_hex`, `aead_seal`, `aead_open`, `generate_key`, `generate_nonce`, `CryptoError` | RFC 8439 AEAD |
| `std/csv` | RFC 4180 CSV parser & serializer | `parse(source)`, `parse_records(source)`, `stringify(rows)`, `CsvError` | Pure Wysna |
| `std/encoding` | Base64, Base64URL, Hex & URL codecs | `base64_encode`, `base64_encode_str`, `base64_decode`, `base64_decode_str`, `base64url_*`, `hex_encode`, `hex_decode`, `url_encode`, `url_decode`, `EncodingError` | Pure Wysna |
| `std/environment` | Arguments, cwd & env lookup | `arguments()`, `get(name)`, `has(name)`, `get_or(name, default)`, `current_directory()` | Disabled in `browser-library` |
| `std/files` | Low-level block file handles | `File`, `FileError`, `open(path, mode)`, `create_exclusive(path)`, `File.read`, `write`, `close` | Modes: `0` read, `1` write, `2` append, `3` excl |
| `std/fs` | Filesystem operations | `FsError`, `exists`, `is_dir`, `is_file`, `list_dir`, `size`, `mkdir`, `mkdir_all`, `copy`, `temp_dir`, `walk_dir`, `read_lines`, `remove`, `rename` | Preopen-confined on `wasi-command`; off on `browser-library` |
| `std/http` | Synchronous HTTP/HTTPS client | `make_header`, `request`, `get`, `batch_get`, `batch_get_all`, `post_json`, `header`, `response_text`, `response_json`, `Response`, `Header`, `HttpError` | Native-cli (`libcurl >= 8.3.0`); unavailable on WASI/browser |
| `std/io` | UTF-8 text file & stdio wrappers | `read_text`, `write_text`, `read_line`, `read_all`, `flush`, `Line` | Disabled in `browser-library` |
| `std/json` | Bounded JSON parse & compact emit | `Value`, `JsonError`, `parse`, `parse_with_limits`, `stringify`, `null`, `boolean`, `number`, `string`, `array`, `object`, `from_int/float/bool/str`, `get`, `at`, `to_*`, `get_required`, `get_str/int/float/bool`, `get_optional_*` | Preserves numeric lexical spelling; deterministic sorted keys |
| `std/math` | IEEE-754 math & constants | `PI`, `E`, `TAU`, `INF`, `NAN`, `inf`, `nan`, `sqrt`, `pow`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `hypot`, `fmod`, `floor`, `ceil`, `round`, `trunc`, `abs`, `abs_int`, `min`, `max`, `min_int`, `max_int`, `clamp`, `clamp_int`, `log`, `log2`, `log10`, `exp`, `is_nan`, `is_inf`, `is_finite`, `to_radians`, `to_degrees` | Zero host capabilities; safe everywhere |
| `std/parse` | Safe numeric string parsing | `parse_int(text) -> int ! ParseError`, `parse_float(text) -> float ! ParseError`, `ParseError` | Pure Wysna |
| `std/path` | Portable path utilities | `is_abs`, `is_absolute`, `join`, `normalize`, `basename`, `dirname`, `ext`, `stem`, `with_ext` | Pure Wysna |
| `std/process` | Bounded shell-free child exec | `run(exe, argv, timeout_ms)`, `capture(exe, argv, timeout_ms, max_bytes)`, `ProcessOutput`, `ProcessError` | Native-cli only; timeout `1..600000` ms |
| `std/rand` | Seeded PRNG & CSPRNG | `Rng`, `rng(seed)`, `next_int`, `int_range`, `float01`, `bool_next`, `bytes`, `choice`, `shuffle`, `secure_bytes`, `secure_int_range`, `uuid_v4`, `RandError` | Deterministic `Rng` available everywhere |
| `std/regex` | Linear-time Thompson NFA regex | `Regex`, `RegexError`, `compile`, `is_match`, `find`, `find_all`, `replace`, `replace_all`, `split`, `escape` | Zero backtracking ReDoS risk |
| `std/resources` | Explicit opaque handle lifetimes | `Resource`, `ResourceError`, `error`, `acquire(handle, dispose)`, `borrow()`, `close()`, `scope(resource, body)` | Enforces single owner + scope cleanup |
| `std/result` | Error channel combinators | `map_error(val: T ! E, fn(E) -> F) -> T ! F` | Transforms errors without touching `Ok` payloads |
| `std/test` | Project test assertions | `expect`, `expect_equal_int`, `expect_equal_text`, `expect_equal[T]`, `expect_not_equal[T]`, `expect_close`, `expect_some[T]`, `expect_none[T]`, `fixture_directory()` | Used by `wysna project test` |
| `std/text` | String helpers & Unicode NFC/NFD | `join`, `pad_left`, `pad_right`, `split_whitespace`, `strip_prefix`, `strip_suffix`, `replace_first`, `rfind`, `count`, `lines`, `starts_with`, `ends_with`, `find`, `contains`, `split`, `replace`, `trim_start`, `trim_end`, `trim`, `to_lower`, `to_upper`, `repeat`, `normalize_nfc`, `normalize_nfd`, `canonical_equal` | Unicode 16.0.0 UAX #15 |
| `std/time` | Clocks, timers & ISO-8601 | `unix_seconds`, `now_ms`, `monotonic_ms`, `elapsed_ms`, `sleep`, `from_unix_ms`, `to_unix_ms`, `format_iso8601`, `parse_iso8601`, `DateTime` | `sleep`/wall clock follow target capabilities |
