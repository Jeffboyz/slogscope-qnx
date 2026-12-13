# Naskah demo video <3 menit — SlogScope (YouTube publik, bahasa Inggris)

Format: screen recording terminal + browser. Tanpa musik copyright, tanpa
trademark pihak ketiga. Target durasi 2:30. Semua perintah dari folder repo.

| Waktu | Visual | Narasi (EN) |
|---|---|---|
| 0:00–0:15 | Terminal, file `samples/sensor-fault.log` dibuka sekilas, scroll cepat | "This is a slog2info dump from a QNX 8.0 system that had a bad day. Thousands of lines. Where did it start going wrong — and did this build introduce a new error? SlogScope answers both in five seconds." |
| 0:15–0:40 | Jalankan: `python3 slogscope.py analyze samples/sensor-fault.log --baseline samples/boot-healthy.log --out out` | "One command on the host. No SDP, no hardware, zero dependencies — pure Python. It parses slog2info severities exactly as sys/slog2.h defines them." |
| 0:40–1:10 | Output terminal di-zoom: health score, daftar anomali | "Health score 48 out of 100, grade D. And look at the story it found: a severity escalation in sensorhub, a watchdog signature, an error burst, a repeating CAN fault, and a silent gap where the log itself was overwritten." |
| 1:10–1:40 | Buka `out/report.html` di browser, scroll | "The HTML report is self-contained — safe to share with your team. Severity bars, every anomaly with its line number, the noisiest processes, and the top fault signatures with volatile numbers collapsed, so one fault counts once." |
| 1:40–2:05 | Tampilkan `out/annotated.log` + bagian baseline diff di terminal | "Two artifacts I love: the annotated log — your original evidence with faults marked in place — and the baseline diff: exactly which error signatures are new versus the golden boot log." |
| 2:05–2:25 | Jalankan gate: `python3 slogscope.py analyze samples/sensor-fault.log --baseline samples/boot-healthy.log --fail-on new-errors --out out; echo exit=$?` → exit=2; lalu log sehat → exit=0 | "In CI, --fail-on new-errors exits non-zero when a build introduces a new fault, and zero when it doesn't. That's a regression gate for QNX images." |
| 2:25–2:40 | `python3 -m unittest discover -s tests` hijau + tampilkan `target/qnx_producer.c` sekilas | "Eighteen tests, all green — and verify.py re-checks files, secrets, and the CI gate in one command. The architecture is simple: parse, detect, diff against baseline, write five artifacts, gate the build. And a companion C program using slog2_register and slog2f lets anyone with the free QNX SDP generate a real log on QEMU and run the full loop. SlogScope: know your QNX system is healthy, in five seconds." |

## Checklist upload (tap Jef / langkah terpisah)

- [ ] Rekam layar (terminal font besar, tema terang biar kebaca di HP juri)
- [ ] Upload YouTube **publik**, judul: "SlogScope — QNX 8.0 Log Analyzer & Regression Gate (QNX Global Hackathon 2026)"
- [ ] Deskripsi: 2 kalimat + link repo (setelah push)
- [ ] Durasi final < 3:00, cek tidak ada musik/trademark pihak ketiga
- [ ] Tempel URL video ke form Devpost
