# FIX REPORT — Vibration Trend Classification and Onset Estimation

- **Bounty:** Vibration Trend Classification and Onset Estimation
  (`u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08`, $20,
  tutup 6 Des 2026 21:00 WIB, tanpa blind rounds)
- **Entry diperbaiki:** `~/workspace/makefun/vibration-trend/`, dari commit
  lokal `b5b48c9` (+ `TEST_REPORT.md`, commit `5d84194`)
- **Fixer:** subagent fixer, 29 Nov 2026 ~13:30–13:50 WIB
- **Dasar perbaikan:** `TEST_REPORT.md` (verdict PERLU PERBAIKAN:
  S-1, S-2, S-3, K-1; K-2/K-3 dinilai tidak perlu diubah)
- **VERDICT FIXER: LAYAK SUBMIT** (dari sisi kode; submit tetap langkah
  parent — fixer tidak submit, tidak push, tidak buat repo GitHub)

## 0. Catatan tentang verifikasi dinamis

Berbeda dengan sesi tester (exec/git diblokir oleh pemeriksaan risiko
eksekusi), **di sesi fixer ini exec dan git DIIZINKAN**, sehingga seluruh
verifikasi dinamis di bawah ini benar-benar dijalankan dari sesi ini
(bukan klaim statis): house scorer + 8 dev examples, determinisme 2 run,
runtime n=30000, 14 kasus sintetis target, dan 10 edge case via entry
point asli. Satu-satunya yang TIDAK bisa diulang: suite stress 240 kasus
builder — skrip generatornya tidak ada di repo (hanya `main.py`,
`README.md`, `BUILD_REPORT.md`, `LICENSE`, `TEST_REPORT.md`), jadi angka
stress builder (219/240, onset rise 48% ±4 hari) tetap berstatus klaim
builder yang belum terverifikasi ulang.

## 1. Perbaikan

### S-1 (SEDANG, WAJIB) — dead code `KIT` + `load()` dihapus total

- Konstanta `KIT` (path absolut hardcode ke direktori kit) dan fungsi
  `load()` (membaca `dev-<i>.in` **dan jawaban referensi `dev-<i>.out`**)
  dihapus seluruhnya dari `main.py`.
- Verifikasi: `grep` atas `KIT|load\(|/home|/workspace` di `main.py`
  kini hanya menemukan penyebutan `/input`/`/output` di docstring dan
  di `os.environ.get('MAKEFUN_INPUT_DIR', '/input')` /
  `os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')` — yaitu default
  harness yang diwajibkan spesifikasi kit, bukan pembacaan file di luar
  repo. Tidak ada lagi referensi path absolut maupun pembacaan di luar
  repo di `main.py`. `main.py` kini 722 baris.

### S-2 (SEDANG) — rule C diimplementasikan eksplisit

Fungsi baru `rule_c_applies()` + `_earlier_confirmed_change()` +
`_unconfirmed()` menggantikan fallback lama ("perubahan besar gagal
konfirmasi → `insufficient_data`") di cabang STEP/RISE **dan** SPIKE:

- **Elevated tail readings** dihitung pada normalised active series
  (low operating level sudah digeser naik, jadi semua active reading
  duduk di satu baseline), dengan glitch (hasil `glitch_clean_level`)
  dikeluarkan dari hitungan. Ambang elevated:
  `baseline + max(0.06, 0.5 * fit_mag)`.
- **Midpoint:** `last_active − midpoint(last pre-departure active,
  first elevated tail) < 7 hari`, memakai timestamp active lengkap
  (termasuk glitch) sesuai spesifikasi.
- **Pengecualian (tidak memicu C):** restart transient (median
  reading setelah tail kembali ke baseline), return to earlier high
  regime (level tail cocok dengan level tinggi persisten sebelumnya,
  selisih ≤ 0.10 dex, ≥3 reading), lone glitch (<2 elevated).
- **"Classify any earlier confirmed change as such":** bila ada step
  terkonfirmasi sebelum departure (fit STEP pada level series yang
  dipotong di first-elevated, magnitudo ≥ 0.20 dex, menang BIC lawan
  garis datar, post level datar, konfirmasi penuh di dalam potongan),
  perubahan itu yang dikembalikan. Sengaja STEP-only: rise/spike
  terdahulu tidak diselamatkan di sini (lihat §4).
- **Keputusan akhir `_unconfirmed`:** magnitudo kecil (<0.20 dex) →
  `no_change`; ada perubahan terkonfirmasi lebih awal → perubahan itu;
  rule C terpenuhi → `insufficient_data`; selain itu → `no_change`
  (spesifikasi mendefinisikan `insufficient_data` hanya lewat rules
  A/B/C, dan kasus ambigu C-vs-konfirmasi dikecualikan dari test pack).
- **`fit_mag` kini memakai magnitudo kandidat pemenang** (sebelumnya
  selalu memakai parameter RISE meski QUAD yang menang). Onset
  sustained_rise tidak diubah (tetap memakai changepoint RISE, sesuai
  catatan builder bahwa changepoint QUAD tidak stabil).

#### Temuan penting saat implementasi S-2: batas "2–5" tidak bisa literal

Implementasi pertama memakai batas atas literal (tail >5 → bukan C)
dan **langsung merusak dev-3**: dev-3 (satu-satunya kasus
`insufficient_data` di dev set, referensi `insufficient_data`) ternyata
berbentuk baseline datar lalu lompatan 1,6 dex di t=84,85 dengan **28
elevated tail readings dalam 5,15 hari** (sampling padat di ekor),
midpoint gap 5,16 hari < 7. Jadi rentang "2–5" di brief tidak bisa
menjadi hard cap — yang operatif adalah **uji midpoint + pengecualian**,
dengan hitungan hanya sebagai batas bawah ≥2 (menyingkirkan lone
glitch). Batas atas dihapus; dev-3 kembali PASS dan uji sintetis R1/R2
(§2) mengonfirmasi kedua ujungnya (tail 3 reading maupun 25 reading,
midpoint <7 → `insufficient_data`).

### S-3 (SEDANG) — fallback normalised series bila level series <8

- Bila level series (high level saja) <8 reading setelah glitch-cleaning
  — padahal rules A/B lolos — `classify` kini mem-fit pada
  glitch-cleaned **normalised active series** (semua active reading,
  low level digeser naik) sebagai pengganti, bukan langsung
  `insufficient_data`. Hanya bila normalised series itu pun <8 reading,
  hasilnya tetap `insufficient_data` (`why='level too short even
  normalised'`).
- Helper baru `_clean_series()` mengembalikan juga himpunan indeks
  glitch (dipakai rule C); `normalized_active()` kini mengembalikan
  `(nt, ny, act)`.
- Verifikasi perilaku lama vs baru: kode lama (`git show
  b5b48c9:main.py`) memberi `insufficient_data` (`why='level too
  short'`) pada kedua kasus uji L1/L2; kode baru memberi `no_change`
  (L1) dan `step_stable` onset 18,0 (L2, onset benar 21,0; 18,0 adalah
  reading aktif yang mengapit onset, dalam toleransi ±4 hari).

### K-1 (KECIL) — ekspresi mati di `gap_split` dibersihkan

`len(high_idxs) if False else len(idxs)-len(low_set)` →
`len(idxs)-len(low_set)`.

### K-2 / K-3 (KECIL) — DIPERTAHANKAN, dengan alasan

- **K-2 (`_load_case` menolak n<4):** dipertahankan. Spesifikasi kit
  menjamin input 4–30000 elemen, jadi jalur ini tidak terjangkau saat
  grading; fallback `insufficient_data`-nya aman dan sudah teruji
  (edge case n=1/2/3 → `insufficient_data`, output tetap ditulis).
- **K-3 (direktori input tak terbaca / tanpa `.in` → return 0 tanpa
  output):** dipertahankan. Harness mengisolasi kegagalan per kasus;
  mengubahnya menjadi menulis output untuk kasus yang tidak ada
  inputnya tidak sesuai spesifikasi.

## 2. Verifikasi dinamis (dijalankan di sesi ini)

### 2.1 House scorer + 8 dev examples — 8/8 PASS, score 100

Dijalankan lewat entry point asli + scorer resmi kit
(`program/scorer/main.ts`, mode checker — memverifikasi label DAN onset
±4 hari):

```
{"passed":1,"score":100,"tests_passed":8,"tests_total":8}
```

| case | referensi | hasil |
|---|---|---|
| dev-1 | sustained_rise 42.0869 | sustained_rise 42.02 |
| dev-2 | no_change | no_change |
| dev-3 | insufficient_data | insufficient_data |
| dev-4 | step_stable 74.088 | step_stable 74.15 |
| dev-5 | no_change | no_change |
| dev-6 | step_stable 50.9925 | step_stable 51.04 |
| dev-7 | spike_recovery 38.9931 | spike_recovery 38.99 |
| dev-8 | no_change | no_change |

### 2.2 Determinisme — 2 run byte-identik

`diff -r` atas dua run penuh dev set: identik.

### 2.3 Runtime n=30000 (cap 1200 ms/kasus) — lolos

| kasus | waktu `classify` |
|---|---|
| step, n=30000 | 221 ms |
| rise, n=30000 | 361 ms |
| flat noisy, n=30000 | 210 ms |

Total 13 kasus (3× n=30000 + 10 edge) lewat entry point: 0,90 dtk.

### 2.4 Kasus sintetis target (seed tetap) — 13/13 + 1 tambahan

| kode | kasus | harapan | hasil |
|---|---|---|---|
| R1 | rule C, tail 3 reading, midpoint 2,5 h | insufficient_data | PASS |
| R2 | rule C, tail 25 reading dalam 4 hari | insufficient_data | PASS |
| R3 | restart transient di akhir (naik lalu kembali) | no_change | PASS |
| R4 | return to high regime (midpoint 86,5 h) | no_change | PASS |
| R4b | return to high regime, midpoint 4,5 h — pengecualian yang memutuskan | no_change | PASS |
| R5 | lone glitch di akhir | no_change | PASS |
| R6 | step 10 hari sebelum akhir, midpoint 9,5 h (zona ambigu) | no_change | PASS |
| R7 | step terkonfirmasi @40 + tail rule C | step_stable @40,0 | PASS |
| R8 | departure kecil di akhir (<0,20 dex) | no_change | PASS |
| L1 | S-3: 15 active, 8 low-level, no change | no_change | PASS |
| L2 | S-3: 15 active, 8 low-level, step @21 | step_stable @18,0 | PASS |
| C1 | step biasa @45 | step_stable @45,0 | PASS |
| C2 | spike biasa @40 | spike_recovery @40,0 | PASS |
| C3 | rule B (span <14 hari) | insufficient_data | PASS |

Catatan: R4 lolos lewat uji midpoint (bukan lewat pengecualian regime);
R4b yang secara spesifik menguji cabang pengecualian regime
(`rule_c='return to earlier high regime, not rule C'`). R7 menguji
penyelamatan perubahan terdahulu
(`earlier_change='step_stable at 40.00'`, rule C tail ikut terdeteksi).

### 2.5 Edge cases via entry point — semua menulis output valid, tanpa crash

Kosong, JSON rusak, n=1/2/3/4, konstan 50 reading, 1 spike tunggal,
nilai 0 (ditolak → `insufficient_data`), nilai ekstrem 1e6 lalu 1e-6
→ semua `{"label": ..., "onset_time": ...}` valid; exit code 0.

## 3. Perubahan file

- `main.py` (606 → 722 baris): hapus `KIT`/`load()`; hapus ekspresi
  mati; `rule_c_applies()`, `_earlier_confirmed_change()`,
  `_unconfirmed()`, `_clean_series()` baru; `normalized_active()`
  mengembalikan indeks asli; fallback S-3; `fit_mag` dari kandidat
  pemenang. Tidak ada file lain diubah; tidak ada file biner/`__pycache__`
  di repo.
- `FIX_REPORT.md` (file ini).

## 4. Batasan yang masih terbuka (di luar cakupan fixer ini)

1. **Suite stress 240 kasus builder tidak bisa diulang** — skrip
   generatornya tidak ada di repo. Klaim builder (219/240 label benar,
   onset rise 48% ±4 hari) tetap belum terverifikasi ulang; perbaikan
   ini tidak menyentuh estimator onset rise, jadi kelemahan onset rise
   (limitasi #1 BUILD_REPORT) masih berlaku apa adanya.
2. **Spike 2-reading tetap tidak terdeteksi** (gate ≥3 reading) —
   diakui builder, tidak diubah.
3. **`_earlier_confirmed_change` hanya menyelamatkan STEP terdahulu.**
   Rise/spike terdahulu yang tertutup tail rule-C tidak diselamatkan;
   guard post-level-datar juga menolak rise terpotong (sengaja, untuk
   menghindari false positive pada dev-3).
4. **Zona ambigu (R6):** departure yang gagal konfirmasi tetapi
   midpoint ≥7 hari dijawab `no_change`. Spesifikasi mengecualikan kasus
   seperti ini dari test pack, jadi ini murni judgment call yang
   didokumentasikan, bukan klaim kebenaran.
5. **Interpretasi "2–5" (§1, S-2):** bila hidden rule-C case ternyata
   memakai sampling jarang dengan tail 2–5 reading, implementasi ini
   tetap benar (R1 lolos). Bila hidden case memakai tail padat seperti
   dev-3, implementasi ini juga benar (R2 + dev-3 lolos). Risiko sisa
   hanya bila oracle menghitung "elevated" dengan definisi yang sama
   sekali berbeda — tidak ada bukti untuk itu di kit.

## 5. Checklist sebelum submit (untuk parent)

- [x] Hapus `KIT` + `load()`; verifikasi tidak ada path absolut (S-1)
- [x] Rule C eksplisit + uji sintetis (S-2)
- [x] Fallback normalised series (S-3)
- [x] House scorer 8/8, score 100; determinisme; runtime n=30000 (S-2/S-3)
- [x] Edge cases; commit lokal (FIX_REPORT.md + main.py)
- [ ] Submit — **bukan tugas fixer**; dilakukan parent via pipeline
      (repo GitHub → push → bundle → submit)
