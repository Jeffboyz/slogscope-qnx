# Riset syarat resmi — QNX Global Hackathon 2026 (terverifikasi 12 Des 2026)

Sumber utama: halaman resmi Devpost https://qnx.devpost.com/ (dibaca langsung
12 Des 2026). Fakta di bawah dari halaman itu; yang dari sumber sekunder
ditandai.

## Fakta terverifikasi (Devpost resmi)

- **Deadline submit:** 15 Des 2026 14:00 ET (= **16 Des 2026 02:00 WIB**).
  Periode: 2 Nov 2026 11:00 ET – 15 Des 2026 14:00 ET.
- **Pool:** $50.000+ cash. Grand $10.000; Best of Category $4.000 ×5;
  Runner-Up $2.000 ×5; Honorable Mention $1.000 ×3;
  **Best Codelab/Tutorial $3.500**; Best Use of QNX-specific Technologies
  $3.500; Community Choice = swag + fitur blog (non-cash).
  Total slot cash = 1+5+5+3+2 = **16**.
- **Kategori (pilih 1):** Robotics & Medical; Automotive & Mobility;
  Low-level Software; **Developer Tooling & Host Tools** ← kita;
  Open-Source Contribution & Ports.
- **Yang dibangun:** (a) app/driver/library yang jalan di QNX 8.0 (QEMU/Pi 5
  boleh), ATAU (b) **host tool Windows/macOS/Linux yang build/test/analyze/
  support software target QNX 8.0** ← jalur kita, tanpa hardware.
- **Syarat submit:**
  1. URL repo publik GitHub/GitLab/Bitbucket, open-source, **file lisensi
     terdeteksi di About**, berisi semua source + instruksi build/run, dan
     menunjukkan proyek beneran build/run untuk QNX 8.0 (bukan cuma nyebut
     QNX di README).
  2. Deskripsi teks fitur/fungsi.
  3. **Video demo <3 menit**, publik di YouTube, menunjukkan proyek berfungsi
     di device tujuannya, tanpa trademark/musik copyright pihak ketiga.
     Juri tidak wajib nonton lewat 3 menit.
  4. Instruksi build/run: **versi QNX, target (hardware/QEMU), toolchain**.
  5. Satu kategori dipilih di form.
  6. Bonus Codelab: URL codelab di field khusus form.
- **Evidence of QNX use** wajib dijelaskan. Untuk host tool: output/fungsi
  yang spesifik untuk build/analyze/test/deploy/debug/manage software QNX 8.0.
  Kode POSIX/interpreted/tool di OS lain tetap eligible asal koneksi QNX-nya
  bermakna dan ditunjuk file/fungsi/output-nya.
- **Kriteria juri:** Technological Implementation; Design; Potential Impact;
  Innovation & AI Creativity.
- QNX SDP 8.0 gratis non-komersial via QNX Everywhere; QEMU/Pi 5 cukup,
  tidak wajib hardware. (Download SDP = account-gated → tap Jef kalau mau
  bukti run target; host tool kita tidak membutuhkannya.)

## Dari sumber sekunder (konsisten antar-sumber, belum dari rules PDF)

- Proyek harus baru (2 Nov–15 Des 2026) atau update signifikan setelah 2 Nov.
- Usia 18+; Indonesia tidak termasuk negara terlarang (yang disebut: Brazil,
  Russia, Crimea, Cuba, Iran, North Korea, negara sanksi AS).
- Satu proyek bisa menang 1 overall + 1 bonus + Community Choice.
- Codelab bonus: tutorial ditulis selama periode, mengajarkan task di/untuk
  QNX 8.0, tidak harus tentang proyek sendiri.
- Judging 15–29 Jan 2027; winners ±4 Feb 2027.
- Materi bahasa Inggris (atau terjemahan Inggris).

## Intel rival (penting)

Sudah ada entry Devpost bernama **qnx-logscan** dengan konsep mirip
(parse slog2info → counts/anomali/HTML). Diferensiasi SlogScope yang
ditonjolkan di semua materi: **baseline-diff regression gate + CI exit code**,
**annotated.log write-back**, **health score deterministik**, redaksi untuk
sharing, 4 format input, dan companion C target-side (`slog2_register`/
`slog2f`). Jangan klaim "satu-satunya log analyzer".

## Severity model (dari dokumentasi QNX resmi)

`slog2f()` severity: SLOG2_SHUTDOWN, CRITICAL, ERROR, WARNING, NOTICE, INFO,
DEBUG1, DEBUG2 (nilai 0–7, 0 paling parah). Buffer bisa UNSYNC kalau
overwritten lebih cepat dari dikonsumsi → signature "log-loss" di tool.
