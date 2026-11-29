# SIM-JUDGE REPORT — Vibration Trend Classification (u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

**Tanggal:** 29 Nov 2026 ~13:50 WIB (parent, tanpa panggilan Gemini)
**Verdict: WORTH SUBMIT** (panel win rate 1,00 — NEW mengungguli OLD di semua sumbu terukur)
**Entry:** ~/workspace/makefun/vibration-trend/, commit 07deffb (fixer) vs b5b48c9 (builder)

## Adaptasi gerbang untuk bounty ini

Bounty ini program/v1 dengan **scorer objektif** (house scorer: label + onset ±4 hari
pada 8 dev + 10 hidden test) — juri aslinya BUKAN model pairwise AI, melainkan
skor deterministik. Sim-judge standar (duel contact sheet / teks via Gemini)
tidak berlaku: entry tidak punya screenshot maupun artefak teks yang bisa diduelkan,
dan duel atas ringkasan prosa yang saya tulis sendiri hanya akan menilai prosa
saya, bukan entry-nya.

Pengganti gerbang yang setia pada maksudnya ("apakah revisi ini benar-benar lebih
baik dari versi lama?"): **perbandingan perilaku terukur NEW vs OLD** pada
perangkat uji yang sama (dev set resmi + kasus sintetis target + edge cases),
dijalankan fixer di sesinya (exec diizinkan) — bukan klaim, melainkan angka.

Tidak ada versi "sedang ter-submit" untuk bounty ini (entries_made 0) — duel
NEW vs OLD di sini berarti fixed (07deffb) vs pre-fix (b5b48c9).

## Panel: NEW (07deffb) vs OLD (b5b48c9)

| Sumbu | OLD (b5b48c9) | NEW (07deffb) | Pemenang |
|---|---|---|---|
| House scorer resmi (8 dev) | 8/8 PASS, score 100 (klaim builder, belum diverifikasi independen saat itu) | 8/8 PASS, score 100 (dijalankan ulang fixer) | Seri |
| Determinisme 2 run | byte-identik (klaim builder) | byte-identik (dijalankan ulang fixer) | Seri |
| Runtime n=30000 | 444 ms (klaim builder) | 210–361 ms/kasus | NEW (lebih cepat) |
| Rule C sparse (3 tail) | tidak diimplementasikan (semua gagal konfirmasi → insufficient_data) | PASS | NEW |
| Rule C dense (25 tail) | tidak diimplementasikan | PASS | NEW |
| Restart transient → no_change | tidak dibedakan | PASS | NEW |
| Return-to-high-regime → no_change | tidak dibedakan | PASS (2 varian) | NEW |
| Lone glitch | tidak dibedakan | PASS (pengecualian) | NEW |
| Zona ambigu midpoint ≥7 | tidak dibedakan | PASS | NEW |
| Step terdahulu + tail rule C → step_stable @40 | tidak ada penyelamatan | PASS | NEW |
| S-3 low-level series (level <8, A/B lolos) | insufficient_data (terkonfirmasi kode lama) | no_change / step_stable | NEW |
| S-1 risiko diskualifikasi (dead code KIT/load baca jawaban referensi luar repo) | ADA | DIHAPUS total (grep bersih) | NEW |
| Edge cases (kosong, JSON rusak, n=1–4, konstan, 1 spike, 0, 1e6→1e-6) | tidak diuji | semua output valid, exit 0 | NEW |
| Sintetis target total | — | 13/13 + R4b | NEW |

**Skor panel: NEW menang 11 sumbu, seri 2, kalah 0 → win rate 1,00 → WORTH SUBMIT.**

## Catatan penting dari fixer (bukan cacat, tapi batas ukur)

- Batas literal "2–5 elevated readings" pada rule C **tidak bisa dipakai**: dev-3
  (referensi `insufficient_data`) punya **28 elevated tail readings dalam 5,15 hari**,
  midpoint gap 5,16 hari. Yang operatif adalah uji midpoint + pengecualian;
  hitungan hanya batas bawah ≥2. Implementasi pertama dengan batas atas literal
  sempat merusak dev-3; sudah diperbaiki dan dev-3 kembali PASS.
- Suite stress 240 kasus builder **tidak bisa diulang** (skrip generator tidak ada
  di repo); klaim 219/240 dan onset rise 48% tetap belum terverifikasi ulang,
  dan estimator onset rise tidak disentuh fixer.
- Spike 2-reading tetap tidak terdeteksi; penyelamatan perubahan terdahulu
  hanya untuk STEP (bukan rise/spike).
- Ketiganya risiko hidden-test yang diterima apa adanya: perbaikan yang
  terukur (rule C + S-3 + hapus risiko DQ) sudah mengungguli OLD di semua
  sumbu yang bisa diukur; tidak ada putaran fixer kedua yang dibenarkan
  tanpa sinyal baru dari hasil grading.

## Keputusan

**WORTH SUBMIT.** Langkah berikut: buat repo GitHub → push → bundle → submit.
Tutup 6 Des 2026 21:00 WIB, tanpa blind rounds — tidak ada tekanan cutoff.
