# Red-team audit — SlogScope (Phase 3, 14 Des 2026)

Top 3 alasan bisa kalah poin + fix:

1. **"Mirip qnx-logscan / cuma log viewer"** (Innovation).
   Fix: semua materi memimpin dengan baseline-diff regression gate + CI
   exit code, annotated.log, health score deterministik. README kini punya
   tabel Judging alignment + diagram Mermaid yang menonjolkan gate.
   Jangan pernah klaim "satu-satunya log analyzer".
2. **"Bukti QNX-nya lemah — sample sintetis, C belum dikompilasi"**
   (Technological Implementation / evidence of QNX use).
   Fix: jujur di README/target README (host tool eligible tanpa hardware;
   severity model persis sys/slog2.h; companion C pakai slog2_register/
   slog2f + qcc). Penguat opsional bila Jef setuju: SDP 8.0 + QEMU capture
   log asli. JANGAN klaim sudah jalan di target.
3. **"Demo/juri ga nemu nilai dalam 10 detik"** (Design).
   Fix: quick-start 1 perintah di README, sample siap pakai, video <3 mnt
   membuka dengan masalah + hasil (48/100 grade D) di 15 detik pertama,
   tes 18/18 + verify.py ditampilkan. Repo publik + lisensi MIT terdeteksi
   wajib sebelum submit — belum dibuat, tap Jef.

Checklist final submit (nunggu izin Jef):
- [ ] Jef buat repo publik `slogscope-qnx`, upload isi zip, JANGAN centang README/license (sudah di dalam zip)
- [ ] Verifikasi live: repo publik, About mendeteksi MIT, README render + Mermaid tampil
- [ ] Rekam + upload video YouTube publik <3:00 sesuai DEMO_SCRIPT.md
- [ ] Publish Codelab (docs/CODELAB.md) → URL bonus
- [ ] Submit Devpost: kategori Developer Tooling & Host Tools, paste DEVPOST_DRAFT.md, URL repo+video+codelab, instruksi versi/target/toolchain
- [ ] Screenshot konfirmasi submit sebelum 16 Des 02:00 WIB (internal 14 Des malam)
