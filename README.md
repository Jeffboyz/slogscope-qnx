# Target-side companion (QNX 8.0)

`qnx_producer.c` runs **on QNX 8.0** and logs a healthy-then-faulty
sequence via `slog2_register` / `slog2f` (`<sys/slog2.h>`, libslog2).
It exists so the full loop can be reproduced with the free QNX SDP 8.0
(QNX Everywhere, non-commercial) on QEMU or a Raspberry Pi 5 — no
commercial hardware required.

## Build & run

```sh
# With QNX SDP 8.0 environment sourced (qnxsdp-env.sh):
qcc -Vgcc_ntoaarch64le -o qnx_producer qnx_producer.c -lslog2   # Pi 5 / aarch64
# x86_64 QEMU target: qcc -Vgcc_ntox86_64 -o qnx_producer qnx_producer.c -lslog2

# Copy to the target, then on the target:
./qnx_producer
slog2info -S > /tmp/boot.log

# Back on the host:
python3 ../slogscope.py analyze boot.log --out out
```

Honesty note: SlogScope's host tool and its test suite are fully verified
on Linux. This target snippet follows the documented slog2 API; compiling
and running it requires the SDP download (free, account-gated), which is a
separate step from the host tool and is not claimed as already executed.
