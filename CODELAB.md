# Codelab draft — bonus Best Codelab/Tutorial ($3.500)

Judul: **From slog2info dump to regression gate: analyzing QNX 8.0 logs on
the host in 15 minutes**

Syarat bonus (terverifikasi): tutorial ditulis selama periode submit,
mengajarkan task di/untuk QNX 8.0, tidak harus tentang proyek sendiri;
URL codelab dimasukkan ke field khusus di form Devpost. Draft ini siap
dipublish (mis. GitHub Pages / dev.to / repo markdown) lalu URL-nya ditempel.

---

## What you'll learn

- How QNX 8.0 logging works: slogger2, `slog2info`, and the eight severity
  levels from `sys/slog2.h`
- How to capture a log on a QNX target (QEMU or Raspberry Pi 5) and move it
  to your host
- How to spot the five fault patterns that matter: bursts, repeats,
  escalation, silent gaps, and crash signatures
- How to gate CI on *new* error signatures versus a golden baseline log

## Prerequisites

- A host with Python 3.9+ (Linux/macOS/Windows)
- Optional, for the target half: QNX SDP 8.0 (free for non-commercial use
  via QNX Everywhere) with a QEMU or Raspberry Pi 5 target
- No hardware required to finish the tutorial — sample logs are included

## Step 1 — Understand the severity model (2 min)

QNX slog2 severities run 0–7, lower is worse: `SLOG2_SHUTDOWN`(0),
`CRITICAL`(1), `ERROR`(2), `WARNING`(3), `NOTICE`(4), `INFO`(5),
`DEBUG1`(6), `DEBUG2`(7). When you read a dump, ERROR-and-worse is where
the story is; WARNING is usually where it *started*.

## Step 2 — Capture a log on the target (3 min, optional with SDP)

```c
#include <sys/slog2.h>
/* register a buffer, then log with slog2f(buffer, code, severity, fmt, ...) */
```

Build the companion producer with the QNX toolchain and capture its output:

```sh
qcc -Vgcc_ntoaarch64le -o qnx_producer qnx_producer.c -lslog2
./qnx_producer
slog2info -S > /tmp/boot.log
```

`-S` prints named severities; plain `slog2info` prints numeric ones. A good
analyzer accepts both. No SDP handy? Use the included `sensor-fault.log`
sample — same format, synthetic scenario.

## Step 3 — Analyze on the host (3 min)

```sh
python3 slogscope.py analyze sensor-fault.log \
    --baseline boot-healthy.log --out out
```

Read the console verdict first: health score, then the anomaly list. Open
`out/report.html` for the visual report and `out/annotated.log` to see each
fault marked in the original evidence.

## Step 4 — Read the five fault patterns (4 min)

1. **Escalation** — `WARNING → ERROR → CRITICAL` in one process within a
   minute is a system sliding, not a glitch. Find the first WARNING.
2. **Burst** — many errors in seconds usually means one root cause retrying.
3. **Repeat** — the same signature again and again (numbers collapsed) is a
   chronic fault, not noise.
4. **Silent gap** — no records at all suggests a hang, a dead process, or
   slogger2 buffer overwrite eating your evidence.
5. **Crash signatures** — watchdog, deadline missed, buffer overwritten:
   these lines outrank everything else in the dump.

## Step 5 — Gate CI on new errors (3 min)

Keep a golden boot log from a known-good build. On every new image:

```sh
python3 slogscope.py analyze boot.log --baseline golden-boot.log \
    --fail-on new-errors --out out
```

Exit code `2` means the build introduced a new error signature — fail the
pipeline and attach `out/summary.md` to the ticket. Exit `0` means no new
faults. Add `--redact` before sharing reports outside your team.

## Wrap-up

You captured QNX 8.0 logs, read them like a fault story instead of a wall
of text, and turned "did we break something?" into an automated gate.
Next steps: live-tail analysis, trace-event import, and per-process health
trends across builds.
