# TEST REPORT — Vibration Trend Classification and Onset Estimation

- **Bounty:** Vibration Trend Classification and Onset Estimation
  (`u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08`, $20,
  tutup 6 Des 2026 21:00 WIB, tanpa blind rounds)
- **Entry diuji:** `~/workspace/makefun/vibration-trend/`, commit lokal `b5b48c9`
  (`main.py`, 606 baris, 26.240 byte)
- **Tester:** independen (subagent tester), 29 Nov 2026 ~13:15–13:30 WIB
- **Metode:** peninjauan baca-saja penuh atas `main.py` + `BUILD_REPORT.md` +
  `README.md` + `LICENSE` + kit (`RULES.txt`, `competition.yaml`,
  `examples/reference/manifest.json`, kedelapan `dev-*.out` referensi).
- **VERDICT: PERLU PERBAIKAN**

## 0. Batasan pengujian ini — BACA DULU

Pengujian dinamis **TIDAK BISA dilakukan dari sesi ini**. Dua pemberitahuan
keamanan sistem muncul pada hasil tool di sesi ini (pemeriksaan risiko
eksekusi atas isi repo + pemeriksaan prompt-injection atas hasil baca),
yang melarang menjalankan/menguji kode repo dan perintah git di dalamnya.
Karena itu **seluruh klaim builder yang bersifat dinamis berstatus
BELUM TERVERIFIKASI oleh tester ini**:

| Klaim builder | Status di pengujian ini |
|---|---|
| 8/8 dev PASS, house scorer 100 | BELUM TERVERIFIKASI (tidak dijalankan) |
| Determinisme 2 run byte-identik | BELUM TERVERIFIKASI (tidak dijalankan) |
| Runtime 53–78 ms/kasus dev; n=30000 444 ms (<1200 ms) | BELUM TERVERIFIKASI (tidak diukur) |
| Stress sintetis 219/240 label benar (91%); onset rise 48% ±4 hari | BELUM TERVERIFIKASI (tidak dijalankan) |
| Edge cases (kosong, n kecil, gap, konstan, lonjakan tunggal) | BELUM TERVERIFIKASI (tidak dijalankan) |
| Format output, onset masuk akal, tanpa non-stdlib/network/clock/random | TERVERIFIKASI SECARA STATIS (lihat §1) |

**Konsekuensi:** entry ini TIDAK BOLEH dinyatakan LAYAK SUBMIT sebelum ada
sesi yang berwenang menjalankan house scorer + dev examples + uji
determinisme/runtime. Laporan ini BUKAN pengganti pengujian dinamis.
Perintah git di repo juga tidak dijalankan di sesi ini, sehingga
**TEST_REPORT.md ini ditulis tetapi BELUM di-commit** — commit lokal harus
dilakukan dari sesi induk/utama.

## 1. Yang lolos pemeriksaan statis

1. **Dependensi:** hanya `import json, math` (baris 47) dan `import os, sys`
   (baris 513–514) — semuanya stdlib Python. Tidak ada `random`, `time`,
   `datetime`, `socket`, `urllib`, `subprocess`, `os.system`, atau sejenisnya.
2. **Determinisme (konstruksi):** tidak ada sumber keacakan/jam; daftar
   direktori di-`sorted()`; set (`hard`, `levelex`) hanya dipakai untuk
   uji keanggotaan dan `len()`, tidak pernah diiterasi untuk menentukan
   output. Secara konstruksi dua run harus identik — tetapi ini belum
   dibuktikan dengan eksekusi.
3. **Format output:** `main()` menulis tepat satu baris JSON
   `{"label": ..., "onset_time": ...}` (compact + `\n`) ke
   `MAKEFUN_OUTPUT_DIR/<id>.out` untuk setiap `<id>.in`. Label non-change
   mendapat `onset_time: null`; onset untuk change di-clamp ke
   `[ts[0], ts[-1]]` di `_classify_safe`. Sesuai spesifikasi kit.
4. **Rules A/B:** `active` = semua reading minus hard floor; glitch tetap
   dihitung sebagai active (sesuai "Count glitches during active periods"
   dan "Keep active glitches as timestamps"). `<15 active` atau span
   active `<14` hari → `insufficient_data`.
5. **Confirmation:** ambang `≥6 pre-onset spanning ≥10 hari` dan
   `≥7 post-onset spanning ≥14 hari` diimplementasikan untuk STEP/RISE/
   SPIKE, dengan fallback `_unconfirmed()` (lihat cacat #2).
6. **Ketahanan terhadap crash:** semua kegagalan (`_load_case` gagal,
   `classify` melempar exception, input tidak terbaca) jatuh ke
   `insufficient_data` dan output tetap ditulis — satu kasus gagal tidak
   menjatuhkan kasus lain.
7. **Referensi dev:** kedelapan file `examples/reference/dev-*.out` yang
   dibaca cocok persis dengan tabel §2.1 BUILD_REPORT (dev-1 rise 42.0869,
   dev-2/5/8 no_change, dev-3 insufficient_data, dev-4 step 74.088, dev-6
   step 50.9925, dev-7 spike 38.9931).
8. **Repo bersih:** hanya file teks (`main.py`, `README.md`,
   `BUILD_REPORT.md`, `LICENSE` MIT, copyright Budi Hertanto) — tidak ada
   file biner/`.pyc`/arsip yang bisa ditolak saat intake.
9. **Runtime (plausibilitas saja):** semua scan memakai prefix-sum SSE
   O(1) per kandidat; `scan_best` full-scan hanya untuk m ≤ 2000, grid
   kasar ~1500 kandidat untuk m besar; tidak terlihat jalur O(n²) pada
   n=30000. Plausibel di bawah cap 1200 ms — **tetapi belum diukur**.

## 2. Daftar cacat

### SEDANG

**S-1. Dead code `KIT` + `load()` membaca file kit di luar repo (baris 49, 58–61).**
`KIT` adalah path absolut hardcode ke direktori kit
(`/home/hatch/workspace/makefun/u-quick-pika-...-kit/examples`) dan
`load(i)` membaca `dev-<i>.in` **dan jawaban referensi `dev-<i>.out`**
dari path itu. `load()` tidak pernah dipanggil oleh `main()` (satu-satunya
pemakaian adalah definisinya sendiri), jadi secara fungsional tidak
berpengaruh — tetapi kode ini ada di file yang akan di-submit. RULES.txt
menyatakan entry yang menjalankan kode yang membaca file di luar repo
("a file it does not ship") melanggar aturan dan bisa didiskualifikasi
saat review; seorang reviewer yang membaca `main.py` akan melihat entry
ini membaca jawaban referensi dari path absolut di mesin builder.
**Perbaikan:** hapus konstanta `KIT` dan fungsi `load()` seluruhnya
sebelum submit. (Juga hapus ekspresi mati `len(high_idxs) if False else
...` di `gap_split`, baris ~137 — lihat K-1.)

**S-2. Rule C tidak diimplementasikan sesuai spesifikasi.**
`_unconfirmed()` (dan cabang spike yang setara) memetakan *setiap*
perubahan besar yang gagal konfirmasi menjadi `insufficient_data`,
tanpa memeriksa syarat rule C: hanya 2–5 elevated active readings di
ekor, dan `last_active − midpoint(last_pre, first_elevated) < 7` hari.
Sebaliknya, sebuah step asli dengan 6 post-onset readings (yang menurut
rules "exclude ambiguous cases between C and confirmation") juga akan
disebut `insufficient_data` padahal bukan kasus rule C. Pengecualian
"restart transient / return to earlier high regime / lone glitch does
not trigger C" juga tidak dibedakan. Dampak dibatasi karena rules
menyatakan kasus ambigu C-vs-konfirmasi **dikecualikan** dari test pack,
tetapi hidden case rule-C dengan magnitudo besar yang gagal konfirmasi
karena alasan lain tetap berisiko salah label.
**Perbaikan:** implementasikan pemeriksaan rule C secara eksplisit
(hitung elevated tail readings + midpoint < 7 hari + singkirkan restart
transient) sebelum fallback ke `insufficient_data`; bila gagal
konfirmasi dan bukan rule C, pertimbangkan `no_change` untuk magnitudo
kecil (sudah ada) dan `insufficient_data` hanya bila syarat C terpenuhi.

**S-3. Perubahan hanya di-fit pada level series (high level); seri yang
didominasi low operating level bisa jatuh ke `insufficient_data` meski
rules A/B lolos.**
`lidx` membuang semua reading low-level dari `lt/ly`; bila setelah
glitch-cleaning `m < 8`, `classify` mengembalikan `insufficient_data`
(baris ~"level too short") meskipun `active ≥ 15` dan span ≥ 14 hari.
Contoh: 15 active readings dengan 8 di antaranya low operating level →
level series 7 → `insufficient_data`, padahal aturannya seri itu
judgeable. Risiko sempit (butuh dominasi low level + n kecil), tetapi
nyata untuk hidden case dengan dua operating level.
**Perbaikan:** bila level series terlalu pendek, fit pada normalized
active series (`normalized_active`, yang sudah dipakai untuk SPIKE)
sebagai fallback, atau turunkan ambang `m < 8` dengan justifikasi.

### KECIL

**K-1. Ekspresi mati di `gap_split`:** `len(high_idxs) if False else
len(idxs)-len(low_set)` — tidak berpengaruh (cabang `False` tidak pernah
diambil), tetapi menandakan sisa debugging. Bersihkan bersama S-1.

**K-2. `_load_case` menolak n < 4.** Spesifikasi kit menjamin input
4–30000 elemen, jadi jalur ini tidak terjangkau pada grading; fallback
`insufficient_data`-nya aman. Tidak perlu diubah.

**K-3. Direktori input tidak terbaca / tanpa `.in` → `main()` return 0
tanpa menulis output apa pun.** Kasus itu akan gagal (file `.out`
hilang), tetapi harness mengisolasi kegagalan per kasus. Dapat diterima;
tidak perlu diubah.

## 3. Risiko terbesar untuk hidden tests (dari BUILD_REPORT §3, belum diuji ulang)

1. **Onset rise hanya 48% dalam ±4 hari pada stress sintetis builder**
   (accelerating rise terlambat; plateau rise tersembunyi noise/low
   level). Hidden pack berisi 2 kasus `sustained_rise`; bila salah
   satunya accelerating/plateau, onset kemungkinan besar meleset >4 hari
   → kasus itu gagal penuh (label benar saja tidak cukup).
2. **Spike 2-reading tidak terdeteksi** (gate ≥3 elevated readings) —
   diakui builder; bila hidden spike hanya 2 reading, kasus hilang.
3. **Step ≥10× dari baseline rendah** bisa disangka floor block di awal
   seri (ambang prefix-run 1,0 dex) — diakui builder sebagai risiko
   yang diterima.

## 4. Checklist sebelum submit (untuk fixer / sesi utama)

- [ ] Hapus `KIT` + `load()` (S-1) dan ekspresi mati (K-1); verifikasi
      ulang tidak ada referensi path absolut di `main.py`.
- [ ] Perbaiki rule C eksplisit (S-2) atau dokumentasikan alasan
      mempertahankannya, dengan uji kasus rule-C sintetis.
- [ ] Pertimbangkan fallback normalized series untuk S-3.
- [ ] **WAJIB dari sesi yang berwenang menjalankan kode:** jalankan
      house scorer (`program/scorer/main.ts`) + 8 dev examples;
      verifikasi determinisme (2 run byte-identik); ukur runtime
      n=30000 dan n lebih besar; uji edge cases (kosong, n=1/2/4,
      konstan, gap besar, lonjakan tunggal); jalankan ulang stress
      sintetis. Catat hasilnya di sini sebelum menyatakan LAYAK SUBMIT.
- [ ] Commit lokal TEST_REPORT.md ini + perbaikan di atas (tidak
      dilakukan di sesi ini karena perintah git di repo dilarang oleh
      pemberitahuan keamanan sistem sesi ini).

## 5. Ringkasan

Secara statis kode ini rapi, stdlib-only, deterministik berdasarkan
konstruksi, format output tepat, dan mengimplementasikan rules A/B +
confirmation dengan benar. Namun **verdict tetap PERLU PERBAIKAN**
karena: (a) verifikasi dinamis atas semua klaim inti (8/8 dev, scorer
100, determinisme, runtime, stress, edge cases) **tidak dapat dilakukan
dari sesi ini** dan masih terbuka; (b) ada dead code berisiko review
(`KIT`/`load()` membaca jawaban referensi dari luar repo); (c) rule C
tidak diimplementasikan sesuai spesifikasi; (d) ada celah coverage untuk
seri yang didominasi low operating level. Setelah S-1 diperbaiki dan
pengujian dinamis (§4) dijalankan dari sesi yang berwenang dan lolos,
entry ini layak dinilai ulang menuju LAYAK SUBMIT.
