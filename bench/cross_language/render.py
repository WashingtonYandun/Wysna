#!/usr/bin/env python3
"""Render the checked benchmark measurements as a browser-portable report."""
import argparse
from html import escape
import json
import os
from pathlib import Path

NAMES = {
    "c": "C (clang -O3)",
    "wysna_baseline": "Wysna baseline",
    "wysna": "Wysna candidate",
    "go": "Go",
    "rust": "Rust",
    "python": "Python",
    "javascript": "JavaScript",
    "java": "Java",
    "zerolang": "ZeroLang",
}
CASES = {
    "startup": "CLI startup",
    "json_1000": "JSON · 1,000 records",
    "json_10000": "JSON · 10,000 records",
    "ledger_1000": "Rollback · 2,000 ops",
    "ledger_20000": "Rollback · 40,000 ops",
    "nbody_500k": "N-Body · 500,000 steps",
    "mandelbrot_401": "Mandelbrot · 401×401",
    "sieve_100k_x20": "Sieve · 100,000 × 20",
    "matmul_128": "Matmul FP64 · 128×128",
    "binary_trees_14": "Binary Trees · depth 14",
    "storage_7": "Storage AWFY · depth 7 × 5",
    "base64_16k_x40": "Base64 · 16 KiB × 40",
    "csv_agg_25000": "CSV ETL · 25,000 rows",
}
BUILD_KINDS = {
    "release_rebuild": "Release binary",
    "bytecode_rebuild": "JVM compilation",
    "syntax_check": "Syntax check",
}
STYLES = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #152738; background: #f4f7fa; }
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; line-height: 1.55; }
main, header > div { width: min(1120px, calc(100% - 34px)); margin: 0 auto; }
header { padding: 40px 0; background: #112e44; color: white; }
header p { color: #d0e0ed; max-width: 74ch; }
h1 { font-size: clamp(1.95rem, 5vw, 3rem); line-height: 1.1; letter-spacing: -.035em; margin: 0; }
main { padding: 24px 0 48px; }
h2 { margin: 26px 0 10px; letter-spacing: -.016em; }
p { max-width: 89ch; }
a { color: #145781; }
nav { display: flex; flex-wrap: wrap; gap: 8px 20px; }
.scroll { overflow-x: auto; margin: 12px 0 18px; border: 1px solid #d9e1e9; border-radius: 6px; background: white; }
table { border-collapse: collapse; min-width: 700px; width: 100%; font-variant-numeric: tabular-nums; font-size: .91rem; }
caption { padding: 10px; text-align: left; color: #52697b; }
th, td { padding: 9px 11px; border-bottom: 1px solid #e0e8ee; text-align: right; white-space: nowrap; }
th:first-child { text-align: left; }
thead { background: #eaf0f5; }
tbody tr:last-child > * { border-bottom: 0; }
td[data-focus] { background: #eaf5ef; font-weight: 720; color: #165246; }
small { display: block; color: #536a7b; }
code, dd { overflow-wrap: anywhere; }
dt { font-weight: 680; }
dd { margin-left: 0; margin-bottom: 8px; }
"""


def number(value, digits=2):
    return f"{value:,.{digits}f}"


def table(caption, headings, rows):
    columns = "".join(f'<th scope="col">{title}</th>' for title in headings)
    rendered = []
    for label, values in rows:
        cells = []
        for name, value in values:
            emphasis = " data-focus" if name == "wysna" else ""
            cells.append(f"<td{emphasis}>{value}</td>")
        rendered.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
    return (
        f'<div class="scroll" tabindex="0" role="region" aria-label="{escape(caption)}"><table>'
        f'<caption>{caption}</caption><thead><tr>{columns}</tr></thead>'
        f'<tbody>{"".join(rendered)}</tbody></table></div>'
    )


def runtime_tables(result, keys):
    timing_rows = []
    memory_rows = []
    for key, name in CASES.items():
        if key not in result["runtime"]:
            continue
        medians = []
        rss = []
        for engine in keys:
            stats = result["runtime"].get(key, {}).get(engine)
            if stats is None:
                medians.append((engine, "—<small>unsupported</small>"))
                rss.append((engine, "—"))
            else:
                std = stats.get("stddev_ms")
                std_label = f' ±{number(std)}' if std is not None else ''
                medians.append((engine, f'{number(stats["p50_ms"])}<small>p95 {number(stats["p95_ms"])}{std_label}</small>'))
                rss.append((engine, number(stats["p50_rss_bytes"] / 2**20)))
        timing_rows.append((name, medians))
        memory_rows.append((name, rss))
    headings = ["Workload", *(NAMES[key] for key in keys)]
    return (
        table("Latency in milliseconds · median on top and p95 ± stddev below", headings, timing_rows),
        table("Median peak RSS in MiB per process", headings, memory_rows),
    )


def build_tables(result, keys):
    edit_rows = []
    size_rows = []
    size_workloads = ("startup", "json", "ledger", "nbody", "mandelbrot", "sieve", "matmul", "binary_trees", "storage", "base64", "csv_agg")
    active_size_workloads = [
        w for w in size_workloads
        if any(
            (w in (result.get("java_class_bytes") or {})) or (w in (result.get("binary_bytes", {}).get(k) or {}))
            for k in keys
        )
    ]
    for key in keys:
        edit = result.get("edited_cli", {}).get(key)
        cold = result.get("cold_json_build_ms", {}).get(key)
        if edit is not None:
            edit_rows.append((NAMES[key], [
                ("", BUILD_KINDS[edit["kind"]]),
                (key, number(edit["p50_ms"])),
                ("", number(cold) if cold is not None else "—"),
            ]))
        if key == "java":
            sizes = result.get("java_class_bytes")
            artifact = ".class files"
        else:
            sizes = result.get("binary_bytes", {}).get(key)
            artifact = "Native executable" if sizes else "Interpreted script"
        cells = [("", artifact)]
        for workload in active_size_workloads:
            cells.append((key, number(sizes[workload] / 1024, 1) if (sizes and workload in sizes) else "—"))
        size_rows.append((NAMES[key], cells))
    return (
        table("Build and verification probes",
              ["Language", "Operation", "Edit p50 (ms)", "Cold JSON (ms)"], edit_rows),
        table("Produced artifact sizes in KiB",
              ["Language", "Artifact", *active_size_workloads], size_rows),
    )


def baseline_summary(result):
    if "wysna_baseline" not in result["versions"]:
        return ""
    rows = []
    for key, name in CASES.items():
        if key not in result["runtime"] or "wysna_baseline" not in result["runtime"][key]:
            continue
        previous = result["runtime"][key]["wysna_baseline"]["p50_ms"]
        current = result["runtime"][key]["wysna"]["p50_ms"]
        rows.append((name, [("", number(previous)), ("wysna", number(current)),
                            ("", f"{number(current / previous)}×")]))
    if "wysna_baseline" in result.get("edited_cli", {}):
        prior_edit = result["edited_cli"]["wysna_baseline"]["p50_ms"]
        edit = result["edited_cli"]["wysna"]["p50_ms"]
        rows.append(("Rebuild edited CLI", [("", number(prior_edit)), ("wysna", number(edit)),
                                            ("", f"{number(edit / prior_edit)}×")]))
    return table("Baseline and candidate SDK in the same run · medians in ms",
                 ["Metric", "Baseline", "Candidate", "Candidate / baseline"], rows)


def encoding_section(encoding, data_link):
    if not encoding:
        return ""
    fixtures = {
        "unescaped_unicode": "Unescaped Unicode",
        "mixed_escapes": "Unicode with escapes",
    }
    rows = []
    for key, name in fixtures.items():
        samples = encoding["fixtures"][key]
        before = samples["reference"]["p50_ms"]
        after = samples["candidate"]["p50_ms"]
        rows.append((name, [
            ("", number(samples["input_bytes"], 0)),
            ("", number(before)),
            ("wysna", number(after)),
            ("", f"{number(after / before)}×"),
        ]))
    matrix = table("JSON string serialization · median in ms",
                   ["Input", "Bytes", "PR #189", "Candidate", "Candidate / PR #189"], rows)
    return f"""<h3>JSON Serialization in Wysna</h3>
<p>Compared the PR #189 SDK against the text-span optimization. Each cell summarizes 30 processes and each output matched the expected JSON string.</p>
{matrix}
<p><a href="{data_link}">Serialization samples</a></p>"""


def unsupported_section(result):
    unsupported = result.get("unsupported_workloads") or {}
    if not unsupported:
        return ""
    items = []
    for key, workloads in unsupported.items():
        label = escape(NAMES.get(key, key))
        for suite, reason in workloads.items():
            items.append(f"<dt>{label} · {escape(suite)}</dt><dd>{escape(reason)}</dd>")
    if not items:
        return ""
    return f"<section id=\"unsupported\"><h2>Unsupported workloads under strict equivalence</h2><dl>{''.join(items)}</dl></section>"


def render(result, result_link, encoding=None, encoding_link=None):
    keys = [key for key in NAMES if key in result["versions"]]
    peers = [NAMES[key] for key in keys if key not in ("wysna", "wysna_baseline")]
    peer_text = ", ".join(peers[:-1]) + f" and {peers[-1]}" if len(peers) > 1 else (peers[0] if peers else "")
    protocol = result["protocol"]
    samples = sum(stats["n"] for variants in result["runtime"].values() for stats in variants.values())
    checks = sum(result["validation_checks"].values())
    latency, memory = runtime_tables(result, keys)
    builds, size = build_tables(result, keys)
    versions = "".join(f"<dt>{NAMES[key]}</dt><dd>{escape(result['versions'][key])}</dd>" for key in keys)
    sdks = ""
    for key, sdk in result["wysna_sdks"].items():
        revision = escape(sdk["source_commit"] or "no manifest")
        sdks += f"<dt>{NAMES[key]} · revision</dt><dd><code>{revision}</code></dd>"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wysna · Performance Benchmark ({escape(peer_text)})</title>
<style>{STYLES}</style>
</head>
<body>
<header><div>
<h1>Wysna vs {escape(peer_text)}</h1>
<p>{number(samples, 0)} measured processes · {checks} input/output checks · 0 model calls</p>
</div></header>
<main>
<nav aria-label="Sections"><a href="#progress">Wysna Delta</a><a href="#runtime">Runtime</a>
<a href="#compilation">Compilation</a><a href="#methodology">Methodology &amp; Data</a></nav>
<section id="progress"><h2>Wysna performance delta</h2>
{baseline_summary(result)}
<p>A ratio below 1 indicates a reduction in execution time. Small differences require repeated measurement.</p>
</section>
<section id="runtime"><h2>Runtime and memory</h2>
<p>Latency includes launching a new process, completing the workload, and writing output. The Java JVM starts fresh on every sample.</p>
{latency}{memory}
{encoding_section(encoding, encoding_link)}
</section>
<section id="compilation"><h2>Compilation and artifact size</h2>
{builds}
<p>Cold JSON compilation uses one sample per toolchain. Edited CLI rebuild uses {protocol["build_samples"]} samples. The Java column measures <code>javac</code>.</p>
{size}
<p>Java uses the JVM and, for JSON, Jackson Core 2.21.5 ({number(result["java_dependency"]["bytes"] / 1024, 1)} KiB). Executable sizes correspond to each measured release profile.</p>
</section>
{unsupported_section(result)}
<section id="methodology"><h2>Methodology and data</h2>
<p>{protocol["samples"]} recorded processes per cell and {protocol["warmups"]} warmups. Serial order rotated with seed {protocol["order_seed"]}. JSON validates types and aggregates records, and rollback preserves committed state when rejecting duplicates. <code>wait4</code> records peak RSS.</p>
<p>{escape(result["hardware"].replace(chr(10), " · "))}<br>{escape(result["os"].replace(chr(10), " · "))}</p>
<dl>{versions}{sdks}</dl>
<p><a href="{result_link}">Samples and JSON results</a> · <a href="README.md">Code and reproduction</a></p>
</section>
</main>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--encoding", type=Path)
    args = parser.parse_args()
    result = json.loads(args.data.read_text(encoding="utf-8"))
    encoding = json.loads(args.encoding.read_text(encoding="utf-8")) if args.encoding else None
    output_dir = args.output.resolve().parent
    result_link = escape(os.path.relpath(args.data, start=output_dir))
    encoding_link = escape(os.path.relpath(args.encoding, start=output_dir)) if args.encoding else None
    args.output.write_text(render(result, result_link, encoding, encoding_link), encoding="utf-8")


if __name__ == "__main__":
    main()
