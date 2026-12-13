# SlogScope — QNX 8.0 log analyzer & regression gate

> Capture `slog2info` on the target. Know in five seconds whether the system
> is healthy, what broke first, and whether this build introduced new errors.

SlogScope is a **host-based developer tool for QNX 8.0** (Linux / macOS /
Windows, pure Python 3.9+ standard library, zero dependencies). It reads
slogger2 dumps captured on a QNX 8.0 target — QEMU, Raspberry Pi 5, or real
hardware — detects faults, and **writes back** shareable artifacts instead of
leaving you to eyeball thousands of log lines.

Built for the **QNX Global Hackathon 2026**, category
**Developer Tooling & Host Tools**.

## The problem

When a QNX system misbehaves in the field or in CI, the evidence is a
`slog2info` dump: thousands of lines across dozens of processes, eight
severity levels (`SLOG2_SHUTDOWN` … `SLOG2_DEBUG2`), and the one line that
matters buried under retries. Reading it by eye is slow, and answering
*"did this build introduce a new error?"* is slower still.

## What it does (read → analyze → write)

**Read** — parses four real-world shapes of QNX log output:

- `slog2info` with named severities (`ERROR`, `WARNING`, …)
- `slog2info` with numeric severities (`0`–`7`, per `sys/slog2.h`)
- ISO-8601 timestamped lines: `2026-12-12T08:00:01Z [ERROR] proc(pid/tid): msg`
- JSON-lines exports, plus a safe fallback that keeps (never drops) odd lines

**Analyze** — QNX-specific fault detection:

- severity & per-process counts, per-minute timeline
- error **bursts** (≥5 errors in 10 s, configurable)
- **repeating faults** grouped by normalized signature (volatile numbers
  collapsed, so `error counter 40` and `error counter 75` are one fault)
- **severity escalation** per process: `WARNING → ERROR → CRITICAL` in 60 s
- **silent gaps** (≥60 s with no records: hang, dead process, buffer loss)
- crash signatures: watchdog, SIGSEGV, panic, deadline missed, slogger2
  buffer overwritten / messages dropped
- deterministic **health score** 0–100 with grade A–F (formula below)
- **baseline diff**: error signatures that are new / resolved / persistent
  versus a known-good log — the regression question, answered directly

**Write** — five artifacts per run:

| File | Purpose |
|---|---|
| `report.html` | self-contained visual report, safe to share |
| `report.json` | machine-readable analysis for CI / dashboards |
| `summary.md` | short Markdown summary for tickets and PRs |
| `annotated.log` | original log with `>>> [ANOMALY:…]` markers injected |
| `timeline.csv` | per-minute severity timeline for spreadsheets |

Plus a **CI gate**: `--fail-on error|critical|new-errors` exits `2`, so a
QNX image pipeline can fail the build when a new fault signature appears.
`--redact` strips IPs, MACs, and home paths from every output before sharing.

## Quick start

```sh
# On the QNX 8.0 target (QEMU / Pi 5 / hardware):
slog2info -S > /tmp/boot.log        # named severities; plain slog2info also works

# On the host:
python3 slogscope.py analyze samples/sensor-fault.log \
    --baseline samples/boot-healthy.log --out out
open out/report.html                # or xdg-open on Linux
```

Expected console output on the bundled fault sample: health score 48/100
(grade D), 10 anomalies including an error burst, a repeating CAN fault,
a severity escalation, a watchdog signature, and a silent gap — plus a
baseline diff listing 7 new error signatures versus the healthy boot.
The healthy sample scores 100/100 (grade A) with zero anomalies.

CI gate example:

```sh
python3 slogscope.py analyze boot.log --baseline golden-boot.log \
    --fail-on new-errors --out out || echo "new QNX errors introduced"
```

## Health score formula

Deterministic and documented — no black box. Start at 100, subtract:
SHUTDOWN ×20 (cap 40), CRITICAL ×7 (cap 35), ERROR ×1.5 (cap 30),
WARNING ×0.4 (cap 12), and 3 per burst/escalation/crash/watchdog/panic
anomaly (cap 15). Clamped to 0–100. Grades: A ≥90, B ≥75, C ≥55, D ≥35, F <35.

## Architecture

```mermaid
flowchart LR
    T["QNX 8.0 target<br/>QEMU / Pi 5 / hardware"] -->|"slog2info dump"| P["Parser<br/>4 formats, SLOG2 severity model"]
    C["target/qnx_producer.c<br/>slog2_register / slog2f"] -.->|"generates real log"| T
    P --> A["Anomaly engine<br/>burst · repeat · gap · escalation · watchdog"]
    A --> H["Health score 0-100<br/>deterministic, documented"]
    A --> D["Baseline diff<br/>new / resolved / persistent"]
    H --> W["5 artifacts<br/>HTML · JSON · MD · annotated.log · CSV"]
    D --> W
    D --> G{"CI gate<br/>--fail-on new-errors"}
    G -->|"new fault"| X["exit 2 — build fails"]
    G -->|"clean"| Y["exit 0 — build passes"]
```


Single-file, dependency-free by design so it runs anywhere a QNX developer
already has Python — including offline build machines.

```
slogscope.py
├── parse_line / parse_log     4 input formats + fallback, severity model
├── detect_anomalies           burst / repeat / gap / escalation / signatures
├── analyze                    counts, timeline, health score
├── diff_baseline              new / resolved / persistent error signatures
├── write_html/json/md/…       the five output artifacts (+ redaction)
└── main (argparse CLI)        analyze subcommand, CI exit codes 0/1/2
samples/                       synthetic original logs + generator script
target/                        QNX-side slog2 producer example (C, qcc)
tests/                         18 unit + end-to-end tests (unittest)
```

## Target-side companion

`target/qnx_producer.c` is a small original QNX 8.0 program using
`slog2_register` / `slog2f` (`<sys/slog2.h>`, `-lslog2`) that emits a
realistic healthy-then-faulty sequence, so anyone with QNX SDP 8.0
(free for non-commercial use via QNX Everywhere) can generate a real log on
QEMU or a Raspberry Pi 5 and feed it to SlogScope. Build instructions are in
`target/README.md`. The host tool itself needs no SDP and no hardware.

## Tests

```sh
python3 -m unittest discover -s tests -v   # 18 tests, all green
```

## QNX connection (for reviewers)

- Input is QNX 8.0 **slogger2 / `slog2info`** output; the severity model is
  exactly `SLOG2_SHUTDOWN`(0) … `SLOG2_DEBUG2`(7) from `sys/slog2.h`.
- Anomaly signatures target QNX realities: watchdog bites, deadline misses,
  slogger2 buffer overwrite (`SLOG2_TYPE_UNSYNC`-style log loss), process
  restarts under the microkernel.
- `target/qnx_producer.c` uses QNX-specific APIs (`slog2_register`,
  `slog2f`, libslog2) and builds with the QNX toolchain (`qcc`).
- Toolchain: host tool = Python 3.9+ stdlib on Linux/macOS/Windows;
  target = QNX SDP 8.0, QEMU or Raspberry Pi 5 (no hardware required).

## Verify before you trust it

```sh
python3 verify.py   # files, MIT license, secret scan, 18 tests, sample run, CI gate
```

## Judging alignment (QNX Global Hackathon 2026)

| Criterion | Where SlogScope answers it |
|---|---|
| Technological Implementation | 4-format parser on the exact `SLOG2_*` severity model, 7 anomaly detectors, baseline-diff engine, 18 green tests, zero dependencies |
| Design | One command, five shareable artifacts, annotated evidence log, redaction before sharing |
| Potential Impact | Turns field/CI log triage from eyeballing thousands of lines into a 5-second check; CI gate stops regressions shipping |
| Innovation & AI Creativity | Baseline-diff regression gate for QNX images + deterministic documented health score — not another log viewer |

## License

MIT — see `LICENSE`. All sample logs are synthetic and original
(`samples/generate_samples.py`); no third-party code, text, or assets.
