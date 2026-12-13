#!/usr/bin/env python3
"""SlogScope — host-side analyzer for QNX 8.0 slogger2 / slog2info logs.

Reads slog2info dumps captured on a QNX 8.0 target (QEMU, Raspberry Pi 5, or
real hardware), detects error bursts / repeats / gaps / severity escalations /
crash signatures, and WRITES shareable artifacts back to disk:

  * report.html        self-contained visual report (no external assets)
  * report.json        machine-readable analysis (CI / dashboards)
  * summary.md         short Markdown summary for tickets and PRs
  * annotated.log      the original log with anomaly markers injected
  * timeline.csv       per-minute severity timeline

It can also diff a log against a known-good baseline and act as a CI gate
(non-zero exit code when new errors appear or a severity threshold is hit).

Pure Python 3.9+ standard library. No QNX SDP, no hardware, no network.
Original work created for the QNX Global Hackathon 2026
(Developer Tooling & Host Tools category). MIT licensed.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path

VERSION = "1.0.0"

# QNX slog2 severity levels (sys/slog2.h): 0 = most severe.
SEVERITY_NAMES = {
    0: "SHUTDOWN", 1: "CRITICAL", 2: "ERROR", 3: "WARNING",
    4: "NOTICE", 5: "INFO", 6: "DEBUG1", 7: "DEBUG2",
}
_NAME_TO_SEV = {v: k for k, v in SEVERITY_NAMES.items()}
_NAME_TO_SEV.update({
    "WARN": 3, "ERR": 2, "CRIT": 1, "FATAL": 1, "DEBUG": 6,
    "INFORMATION": 5, "SLOG2_SHUTDOWN": 0, "SLOG2_CRITICAL": 1,
    "SLOG2_ERROR": 2, "SLOG2_WARNING": 3, "SLOG2_NOTICE": 4,
    "SLOG2_INFO": 5, "SLOG2_DEBUG1": 6, "SLOG2_DEBUG2": 7,
})

CRASH_KEYWORDS = [
    ("watchdog", "watchdog"), ("sigsegv", "crash"), ("segfault", "crash"),
    ("segmentation fault", "crash"), ("core dumped", "crash"),
    ("kernel panic", "panic"), ("panic:", "panic"),
    ("deadline missed", "deadline"), ("deadline miss", "deadline"),
    ("restarting", "restart"), ("process died", "restart"),
    ("terminated abnormally", "restart"), ("shutdown initiated", "shutdown"),
    ("buffer overwritten", "log-loss"), ("unsync", "log-loss"),
    ("messages dropped", "log-loss"), ("log buffer full", "log-loss"),
]


@dataclass
class Record:
    line_no: int
    raw: str
    timestamp: datetime | None = None
    severity: int = 5
    process: str = "unknown"
    pid: int | None = None
    tid: int | None = None
    buffer: str = ""
    code: int | None = None
    message: str = ""
    parsed: bool = True

    @property
    def severity_name(self) -> str:
        return SEVERITY_NAMES.get(self.severity, "INFO")

    @property
    def signature(self) -> str:
        return normalize_message(self.message)


@dataclass
class Anomaly:
    kind: str
    title: str
    detail: str
    line_no: int
    process: str = ""
    count: int = 1
    first_seen: str = ""


def normalize_message(msg: str) -> str:
    """Collapse volatile tokens so the same fault groups together."""
    s = msg.lower()
    s = re.sub(r"0x[0-9a-f]+", "0x#", s)
    s = re.sub(r"\b\d+(?:\.\d+)?\b", "#", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:160]


def parse_severity(token: str) -> int | None:
    t = token.strip().upper().strip("[]<>()")
    if t in _NAME_TO_SEV:
        return _NAME_TO_SEV[t]
    if t.isdigit() and 0 <= int(t) <= 7:
        return int(t)
    return None


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
     "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}

# Format A: ISO-8601  2026-12-12T08:00:01.123Z [ERROR] io-pkt(123/1): msg
_RE_ISO = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)"
    r"\s+\[?(?P<sev>[A-Za-z0-9_]+)\]?\s+"
    r"(?P<proc>[\w.\-/]+)(?:\((?P<pid>\d+)(?:/(?P<tid>\d+))?\))?\s*[:\-]\s*(?P<msg>.*)$")

# Format B: slog2info-style
#   Dec 12 08:00:01.123   1234    1    2    io-pkt    message text
#   Dec 12 08:00:01.123   1234    1    ERROR io-pkt    message text
_RE_SLOG2INFO = re.compile(
    r"^(?P<mon>[A-Z][a-z]{2})\s+(?P<day>\d{1,2})\s+"
    r"(?P<hms>\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+"
    r"(?P<pid>\d+)\s+(?P<tid>\d+)\s+(?P<sev>[A-Za-z0-9_]+)\s+"
    r"(?P<buffer>[\w.\-/]+)\s{2,}(?P<msg>.*)$")

# Format C: bracketed clock  [08:00:01.123] <2> proc: msg
_RE_BRACKET = re.compile(
    r"^\[(?P<hms>\d{2}:\d{2}:\d{2}(?:\.\d+)?)\]\s*"
    r"(?:<(?P<sev>[^>]+)>\s*)?(?P<proc>[\w.\-/]+)\s*[:\-]\s*(?P<msg>.*)$")


def _parse_hms(hms: str, base: datetime) -> datetime:
    main, _, frac = hms.partition(".")
    h, m, s = (int(x) for x in main.split(":"))
    micro = int((frac + "000000")[:6]) if frac else 0
    return base.replace(hour=h, minute=m, second=s, microsecond=micro)


def parse_line(raw: str, line_no: int, year: int = 2026) -> Record:
    line = raw.rstrip("\n")
    stripped = line.strip()
    if not stripped:
        return Record(line_no, line, message="", parsed=False)

    # Format D: JSON lines
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
            sev = obj.get("severity", 5)
            sev_i = sev if isinstance(sev, int) else parse_severity(str(sev))
            ts = None
            if obj.get("timestamp"):
                try:
                    ts = datetime.fromisoformat(
                        str(obj["timestamp"]).replace("Z", "+00:00")).replace(tzinfo=None)
                except ValueError:
                    ts = None
            return Record(
                line_no, line, timestamp=ts,
                severity=sev_i if sev_i is not None else 5,
                process=str(obj.get("process", obj.get("buffer", "unknown"))),
                pid=obj.get("pid"), tid=obj.get("tid"),
                buffer=str(obj.get("buffer", "")), code=obj.get("code"),
                message=str(obj.get("message", "")))
        except (json.JSONDecodeError, TypeError):
            pass

    m = _RE_ISO.match(stripped)
    if m and parse_severity(m.group("sev")) is not None:
        ts_raw = m.group("ts").replace("Z", "")
        ts_raw = re.sub(r"([+-]\d{2}):?(\d{2})$", "", ts_raw)
        try:
            ts = datetime.fromisoformat(ts_raw)
        except ValueError:
            ts = None
        return Record(line_no, line, timestamp=ts,
                      severity=parse_severity(m.group("sev")),
                      process=m.group("proc"),
                      pid=int(m.group("pid")) if m.group("pid") else None,
                      tid=int(m.group("tid")) if m.group("tid") else None,
                      message=m.group("msg"))

    m = _RE_SLOG2INFO.match(stripped)
    if m and m.group("mon") in _MONTHS and parse_severity(m.group("sev")) is not None:
        base = datetime(year, _MONTHS[m.group("mon")], int(m.group("day")))
        return Record(line_no, line, timestamp=_parse_hms(m.group("hms"), base),
                      severity=parse_severity(m.group("sev")),
                      process=m.group("buffer"), buffer=m.group("buffer"),
                      pid=int(m.group("pid")), tid=int(m.group("tid")),
                      message=m.group("msg"))

    m = _RE_BRACKET.match(stripped)
    if m:
        sev = parse_severity(m.group("sev")) if m.group("sev") else 5
        if sev is not None:
            base = datetime(year, 1, 1)
            return Record(line_no, line, timestamp=_parse_hms(m.group("hms"), base),
                          severity=sev, process=m.group("proc"),
                          message=m.group("msg"))

    # Fallback: keep the line, infer severity from keywords, mark unparsed.
    low = stripped.lower()
    sev = 5
    for kw, s in (("critical", 1), ("error", 2), ("fail", 2),
                  ("warning", 3), ("warn", 3)):
        if kw in low:
            sev = s
            break
    return Record(line_no, line, severity=sev, process="unknown",
                  message=stripped, parsed=False)


def parse_log(text: str, year: int = 2026) -> list[Record]:
    records = [parse_line(line, i + 1, year)
               for i, line in enumerate(text.splitlines())]
    return [r for r in records if r.raw.strip()]


# ---------------------------------------------------------------- analysis
@dataclass
class Analysis:
    source: str
    total: int
    parsed: int
    unparsed: int
    severity_counts: dict
    process_counts: dict
    top_signatures: list
    timeline: list
    anomalies: list
    health_score: int
    health_grade: str
    first_ts: str = ""
    last_ts: str = ""
    duration_s: float = 0.0
    records: list = field(default_factory=list, repr=False)


def health_score(sev_counts: Counter, anomalies: list[Anomaly]) -> int:
    """Deterministic 0-100 score. Documented in README; no magic ML."""
    score = 100.0
    score -= min(40, sev_counts.get(0, 0) * 20)   # SHUTDOWN
    score -= min(35, sev_counts.get(1, 0) * 7)    # CRITICAL
    score -= min(30, sev_counts.get(2, 0) * 1.5)  # ERROR
    score -= min(12, sev_counts.get(3, 0) * 0.4)  # WARNING
    score -= min(15, sum(3 for a in anomalies if a.kind in
                         ("burst", "escalation", "crash", "watchdog", "panic")))
    return max(0, min(100, round(score)))


def grade(score: int) -> str:
    return ("A" if score >= 90 else "B" if score >= 75 else
            "C" if score >= 55 else "D" if score >= 35 else "F")


def detect_anomalies(records: list[Record], burst_n: int = 5,
                     burst_window_s: float = 10.0, repeat_n: int = 5,
                     gap_s: float = 60.0) -> list[Anomaly]:
    out: list[Anomaly] = []

    # Crash / watchdog / deadline / log-loss signatures
    for r in records:
        low = r.message.lower()
        for kw, kind in CRASH_KEYWORDS:
            if kw in low:
                out.append(Anomaly(
                    kind, f"{kind.title()} signature in {r.process}",
                    r.message.strip()[:200], r.line_no, r.process, 1,
                    r.timestamp.isoformat() if r.timestamp else ""))
                break

    # Repeating signatures
    sig_groups: dict[str, list[Record]] = defaultdict(list)
    for r in records:
        if r.severity <= 3 and r.signature:
            sig_groups[(r.process, r.signature)].append(r)
    for (proc, sig), group in sorted(sig_groups.items(),
                                     key=lambda kv: -len(kv[1])):
        if len(group) >= repeat_n:
            out.append(Anomaly(
                "repeat", f"Repeated fault x{len(group)} in {proc}",
                group[0].message.strip()[:200], group[0].line_no,
                proc, len(group),
                group[0].timestamp.isoformat() if group[0].timestamp else ""))

    timed = [r for r in records if r.timestamp is not None]

    # Error bursts: >= burst_n records at ERROR-or-worse inside the window
    errors = [r for r in timed if r.severity <= 2]
    i = 0
    while i < len(errors):
        j = i
        while (j + 1 < len(errors) and
               (errors[j + 1].timestamp - errors[i].timestamp).total_seconds()
               <= burst_window_s):
            j += 1
        if j - i + 1 >= burst_n:
            out.append(Anomaly(
                "burst",
                f"Error burst: {j - i + 1} errors in "
                f"{burst_window_s:g}s starting line {errors[i].line_no}",
                errors[i].message.strip()[:200], errors[i].line_no,
                errors[i].process, j - i + 1,
                errors[i].timestamp.isoformat()))
            i = j + 1
        else:
            i += 1

    # Severity escalation per process: WARNING -> ERROR -> CRITICAL in 60 s
    by_proc: dict[str, list[Record]] = defaultdict(list)
    for r in timed:
        if r.severity <= 3:
            by_proc[r.process].append(r)
    for proc, group in by_proc.items():
        sevs = [r.severity for r in group]
        for k in range(len(group) - 2):
            window = group[k:k + 3]
            if (sevs[k] == 3 and sevs[k + 1] == 2 and sevs[k + 2] <= 1 and
                    (window[2].timestamp - window[0].timestamp).total_seconds() <= 60):
                out.append(Anomaly(
                    "escalation", f"Severity escalation in {proc}",
                    "WARNING -> ERROR -> CRITICAL within 60s: " +
                    window[2].message.strip()[:160],
                    window[0].line_no, proc, 3,
                    window[0].timestamp.isoformat()))
                break

    # Silent gaps (possible hang / dead logger)
    for prev, cur in zip(timed, timed[1:]):
        delta = (cur.timestamp - prev.timestamp).total_seconds()
        if delta >= gap_s:
            out.append(Anomaly(
                "gap", f"Silent gap of {delta:.0f}s before line {cur.line_no}",
                "No log records at all — possible hang, dead process, "
                "or slogger2 buffer loss.", cur.line_no, cur.process, 1,
                cur.timestamp.isoformat()))

    out.sort(key=lambda a: a.line_no)
    return out


def analyze(records: list[Record], source: str = "<log>", **kw) -> Analysis:
    sev = Counter(r.severity for r in records)
    proc = Counter(r.process for r in records)
    sig = Counter((r.process, r.signature) for r in records
                  if r.severity <= 3 and r.signature)
    timed = [r for r in records if r.timestamp is not None]
    buckets: dict[str, Counter] = defaultdict(Counter)
    for r in timed:
        buckets[r.timestamp.strftime("%Y-%m-%d %H:%M")][r.severity_name] += 1
    timeline = [{"minute": k, **{SEVERITY_NAMES[i]: buckets[k].get(SEVERITY_NAMES[i], 0)
                                 for i in range(8)}}
                for k in sorted(buckets)]
    anomalies = detect_anomalies(records, **kw)
    score = health_score(sev, anomalies)
    return Analysis(
        source=source, total=len(records),
        parsed=sum(1 for r in records if r.parsed),
        unparsed=sum(1 for r in records if not r.parsed),
        severity_counts={SEVERITY_NAMES[i]: sev.get(i, 0) for i in range(8)},
        process_counts=dict(proc.most_common()),
        top_signatures=[{"process": p, "signature": s, "count": c}
                        for (p, s), c in sig.most_common(10)],
        timeline=timeline, anomalies=anomalies,
        health_score=score, health_grade=grade(score),
        first_ts=timed[0].timestamp.isoformat() if timed else "",
        last_ts=timed[-1].timestamp.isoformat() if timed else "",
        duration_s=((timed[-1].timestamp - timed[0].timestamp).total_seconds()
                    if len(timed) > 1 else 0.0),
        records=records)


def diff_baseline(current: list[Record], baseline: list[Record]) -> dict:
    """Regression diff: error signatures new / resolved / persistent."""
    def sigs(recs):
        c = Counter((r.process, r.signature) for r in recs
                    if r.severity <= 2 and r.signature)
        return c
    cur, base = sigs(current), sigs(baseline)
    fmt = lambda keys, counter: [{"process": p, "signature": s,
                                  "count": counter[(p, s)]}
                                 for p, s in sorted(keys)]
    return {
        "new_errors": fmt(set(cur) - set(base), cur),
        "resolved_errors": fmt(set(base) - set(cur), base),
        "persistent_errors": fmt(set(cur) & set(base), cur),
    }


# ------------------------------------------------------------------ writers
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_PATH_RE = re.compile(r"(?<![\w])/(?:home|Users)/[\w.\-]+")
_MAC_RE = re.compile(r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b")


def redact(text: str) -> str:
    text = _IP_RE.sub("<ip>", text)
    text = _MAC_RE.sub("<mac>", text)
    text = _PATH_RE.sub("/<user>", text)
    return text


def _maybe_redact(text: str, do: bool) -> str:
    return redact(text) if do else text


def write_json(a: Analysis, path: Path, diff: dict | None = None,
               do_redact: bool = False) -> None:
    payload = {
        "tool": "SlogScope", "version": VERSION, "source": a.source,
        "total_records": a.total, "parsed": a.parsed, "unparsed": a.unparsed,
        "first_timestamp": a.first_ts, "last_timestamp": a.last_ts,
        "duration_seconds": a.duration_s,
        "health_score": a.health_score, "health_grade": a.health_grade,
        "severity_counts": a.severity_counts,
        "process_counts": a.process_counts,
        "top_error_signatures": a.top_signatures,
        "timeline_per_minute": a.timeline,
        "anomalies": [asdict(x) for x in a.anomalies],
    }
    if diff is not None:
        payload["baseline_diff"] = diff
    text = json.dumps(payload, indent=2)
    path.write_text(_maybe_redact(text, do_redact) + "\n", encoding="utf-8")


def write_summary_md(a: Analysis, path: Path, diff: dict | None = None,
                     do_redact: bool = False) -> None:
    lines = [
        f"# SlogScope summary — {a.source}", "",
        f"- **Health score:** {a.health_score}/100 (grade {a.health_grade})",
        f"- **Records:** {a.total} ({a.parsed} parsed, {a.unparsed} unparsed)",
        f"- **Window:** {a.first_ts or '?'} → {a.last_ts or '?'} "
        f"({a.duration_s:.0f}s)", "",
        "## Severity counts", "",
        "| Severity | Count |", "|---|---:|",
    ]
    lines += [f"| {k} | {v} |" for k, v in a.severity_counts.items()]
    lines += ["", "## Noisiest processes", ""]
    lines += [f"- `{p}` — {c}" for p, c in list(a.process_counts.items())[:8]]
    lines += ["", f"## Anomalies ({len(a.anomalies)})", ""]
    if a.anomalies:
        lines += [f"- **[{x.kind}]** line {x.line_no}: {x.title} — {x.detail}"
                  for x in a.anomalies]
    else:
        lines.append("- None detected. Clean log.")
    if diff is not None:
        lines += ["", "## Baseline diff", "",
                  f"- New error signatures: **{len(diff['new_errors'])}**",
                  f"- Resolved: {len(diff['resolved_errors'])}",
                  f"- Persistent: {len(diff['persistent_errors'])}"]
        lines += [f"  - NEW `{d['process']}`: {d['signature']} (x{d['count']})"
                  for d in diff["new_errors"]]
    lines += ["", "_Generated by SlogScope (QNX 8.0 host tool)._", ""]
    path.write_text(_maybe_redact("\n".join(lines), do_redact), encoding="utf-8")


def write_annotated(a: Analysis, path: Path, do_redact: bool = False) -> None:
    marks: dict[int, list[Anomaly]] = defaultdict(list)
    for x in a.anomalies:
        marks[x.line_no].append(x)
    out = [f"# Annotated by SlogScope {VERSION} — health "
           f"{a.health_score}/100 ({a.health_grade}), "
           f"{len(a.anomalies)} anomalies"]
    for r in a.records:
        for x in marks.get(r.line_no, []):
            out.append(f">>> [ANOMALY:{x.kind}] {x.title}")
        out.append(r.raw)
    path.write_text(_maybe_redact("\n".join(out) + "\n", do_redact),
                    encoding="utf-8")


def write_timeline_csv(a: Analysis, path: Path) -> None:
    buf = io.StringIO()
    fields = ["minute"] + [SEVERITY_NAMES[i] for i in range(8)]
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(a.timeline)
    path.write_text(buf.getvalue(), encoding="utf-8")


_SEV_COLORS = {"SHUTDOWN": "#7f1d1d", "CRITICAL": "#dc2626", "ERROR": "#ea580c",
               "WARNING": "#d97706", "NOTICE": "#0891b2", "INFO": "#2563eb",
               "DEBUG1": "#6b7280", "DEBUG2": "#9ca3af"}


def write_html(a: Analysis, path: Path, diff: dict | None = None,
               do_redact: bool = False) -> None:
    esc = lambda s: html.escape(_maybe_redact(str(s), do_redact))
    max_sev = max(a.severity_counts.values()) or 1
    bars = "".join(
        f'<div class="bar-row"><span>{k}</span>'
        f'<div class="bar" style="width:{max(1, v * 100 // max_sev)}%;'
        f'background:{_SEV_COLORS[k]}"></div><b>{v}</b></div>'
        for k, v in a.severity_counts.items())
    anomalies = "".join(
        f'<li><span class="tag">{esc(x.kind)}</span> line {x.line_no}: '
        f"<b>{esc(x.title)}</b><br><small>{esc(x.detail)}</small></li>"
        for x in a.anomalies) or "<li>None detected. Clean log.</li>"
    procs = "".join(f"<li><code>{esc(p)}</code> — {c}</li>"
                    for p, c in list(a.process_counts.items())[:10])
    sigs = "".join(
        f"<li><code>{esc(s['process'])}</code> x{s['count']}: "
        f"{esc(s['signature'])}</li>" for s in a.top_signatures) \
        or "<li>No error signatures.</li>"
    diff_html = ""
    if diff is not None:
        new = "".join(f"<li>NEW <code>{esc(d['process'])}</code>: "
                      f"{esc(d['signature'])} (x{d['count']})</li>"
                      for d in diff["new_errors"]) or "<li>No new errors.</li>"
        diff_html = (f"<h2>Baseline diff</h2><p>{len(diff['new_errors'])} new, "
                     f"{len(diff['resolved_errors'])} resolved, "
                     f"{len(diff['persistent_errors'])} persistent.</p>"
                     f"<ul>{new}</ul>")
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>SlogScope report — {esc(a.source)}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:880px;
padding:0 1rem;color:#111827;background:#f9fafb}}
.card{{background:#fff;border:1px solid #e5e7eb;border-radius:12px;
padding:1.25rem;margin:1rem 0}}
.score{{font-size:3rem;font-weight:800}}
.bar-row{{display:flex;align-items:center;gap:.6rem;margin:.25rem 0}}
.bar-row span{{width:90px;font-size:.85rem}}
.bar{{height:14px;border-radius:4px;min-width:2px}}
.tag{{background:#fee2e2;color:#991b1b;border-radius:6px;padding:.1rem .45rem;
font-size:.75rem;font-weight:700;text-transform:uppercase}}
li{{margin:.45rem 0}} code{{background:#f3f4f6;padding:.05rem .3rem;
border-radius:4px}}
</style></head><body>
<h1>SlogScope report</h1>
<p>Source: <code>{esc(a.source)}</code> · {a.total} records
({a.parsed} parsed, {a.unparsed} unparsed) ·
{esc(a.first_ts or '?')} → {esc(a.last_ts or '?')}</p>
<div class="card"><div class="score">{a.health_score}/100
<span style="font-size:1.4rem">grade {a.health_grade}</span></div>
<p>Deterministic health score from severity mix and anomaly count.
See README for the formula.</p>{bars}</div>
<div class="card"><h2>Anomalies ({len(a.anomalies)})</h2><ul>{anomalies}</ul></div>
<div class="card"><h2>Noisiest processes</h2><ul>{procs}</ul>
<h2>Top error signatures</h2><ul>{sigs}</ul>{diff_html}</div>
<p><small>Generated by SlogScope {VERSION}, a host tool for QNX 8.0
slogger2 logs. Self-contained file — safe to share.</small></p>
</body></html>
"""
    path.write_text(doc, encoding="utf-8")


# ---------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="slogscope",
        description="Analyze QNX 8.0 slog2info logs on the host and write "
                    "HTML/JSON/Markdown reports, an annotated log, and a "
                    "per-minute timeline. Optionally diff against a baseline "
                    "and gate CI on new errors.")
    p.add_argument("--version", action="version",
                   version=f"SlogScope {VERSION}")
    sub = p.add_subparsers(dest="command", required=True)
    an = sub.add_parser("analyze", help="analyze a slog2info log file")
    an.add_argument("log", help="path to slog2info dump (or - for stdin)")
    an.add_argument("--out", default="slogscope-out",
                    help="output directory (default: slogscope-out)")
    an.add_argument("--baseline", help="known-good log to diff against")
    an.add_argument("--fail-on", choices=["never", "critical", "error",
                                          "new-errors"], default="never",
                    help="CI gate: exit 2 when this condition is hit")
    an.add_argument("--redact", action="store_true",
                    help="redact IPs, MACs and home paths in all outputs")
    an.add_argument("--burst-count", type=int, default=5)
    an.add_argument("--burst-window", type=float, default=10.0)
    an.add_argument("--repeat-count", type=int, default=5)
    an.add_argument("--gap-seconds", type=float, default=60.0)
    an.add_argument("--year", type=int, default=2026,
                    help="year assumed for slog2info month/day stamps")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.log == "-":
            text, source = sys.stdin.read(), "<stdin>"
        else:
            text = Path(args.log).read_text(encoding="utf-8", errors="replace")
            source = Path(args.log).name
        baseline_records = None
        if args.baseline:
            baseline_records = parse_log(
                Path(args.baseline).read_text(encoding="utf-8",
                                               errors="replace"), args.year)
    except OSError as exc:
        print(f"slogscope: error: cannot read input: {exc}", file=sys.stderr)
        return 1

    records = parse_log(text, args.year)
    if not records:
        print("slogscope: error: log contains no records", file=sys.stderr)
        return 1
    analysis = analyze(records, source, burst_n=args.burst_count,
                       burst_window_s=args.burst_window,
                       repeat_n=args.repeat_count, gap_s=args.gap_seconds)
    diff = (diff_baseline(records, baseline_records)
            if baseline_records is not None else None)

    out = Path(args.out)
    try:
        out.mkdir(parents=True, exist_ok=True)
        write_html(analysis, out / "report.html", diff, args.redact)
        write_json(analysis, out / "report.json", diff, args.redact)
        write_summary_md(analysis, out / "summary.md", diff, args.redact)
        write_annotated(analysis, out / "annotated.log", args.redact)
        write_timeline_csv(analysis, out / "timeline.csv")
    except OSError as exc:
        print(f"slogscope: error: cannot write output: {exc}", file=sys.stderr)
        return 1

    print(f"SlogScope: {analysis.total} records "
          f"({analysis.parsed} parsed, {analysis.unparsed} unparsed)")
    print(f"Health: {analysis.health_score}/100 (grade "
          f"{analysis.health_grade}) · anomalies: {len(analysis.anomalies)}")
    for x in analysis.anomalies[:10]:
        print(f"  [{x.kind}] line {x.line_no}: {x.title}")
    if diff is not None:
        print(f"Baseline diff: {len(diff['new_errors'])} new, "
              f"{len(diff['resolved_errors'])} resolved, "
              f"{len(diff['persistent_errors'])} persistent error signatures")
    print(f"Wrote report.html, report.json, summary.md, annotated.log, "
          f"timeline.csv -> {out}/")

    sev = analysis.severity_counts
    if args.fail_on == "critical" and (sev["CRITICAL"] or sev["SHUTDOWN"]):
        print("slogscope: CI gate failed (critical/shutdown present)",
              file=sys.stderr)
        return 2
    if args.fail_on == "error" and (sev["ERROR"] or sev["CRITICAL"]
                                    or sev["SHUTDOWN"]):
        print("slogscope: CI gate failed (error-or-worse present)",
              file=sys.stderr)
        return 2
    if args.fail_on == "new-errors":
        if diff is None:
            print("slogscope: error: --fail-on new-errors needs --baseline",
                  file=sys.stderr)
            return 1
        if diff["new_errors"]:
            print("slogscope: CI gate failed (new error signatures)",
                  file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
