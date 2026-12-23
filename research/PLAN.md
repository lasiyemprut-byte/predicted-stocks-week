# Brainstorming + Plan — predicted-stocks-week-01 (BUILD session)

## Konteks
- Metrik: MPPM gamma=10, annualized (252), dari 5 return harian equity (split sesi NYSE
  23, 24 early-close, 28, 29, 30 Des 2026). Higher better. Paid wajib MPPM > 0
  (beat hold-cash), >= 10 fills stock di jendela, >= 80% order tagged
  `mf1.<commit8>.<n>`, out_of_class_fills = 0, pre_window_fills = 0.
- Pelajaran arena sebelumnya (Solana paper probe): strategi aktif mudah kalah dari
  hold-cash begitu risiko dihukum. MPPM gamma=10 menghukum variansi sangat keras:
  untuk return harian kecil, MPPM_ann ≈ 252 * (mean_r - 4.5 * var_r). Jadi
  exposure kecil + diversifikasi adalah cara menaikkan mean per satuan variansi;
  leverage/konsentrasi hampir pasti negatif setelah penalti.
- Frontier lawan tidak terukur (pengecualian P17 disetujui pemilik): targetnya
  entri valid, MPPM > 0 dengan probabilitas setinggi mungkin, bukan memaksimalkan
  return mentah.

## Opsi strategi yang dipertimbangkan
1. **Cash-ballasted basket staged (dipilih untuk diuji):** gross exposure kecil
   (15/25/35/50% equity), basket SPY/QQQ + mega-cap likuid, entry bertahap per
   sesi (sekalian memenuhi >= 10 fills), stop-loss portofolio, flatten sesi 5.
2. ETF-only (SPY/QQQ): variansi terendah, tapi mean juga terendah; diuji sebagai
   pembanding (eksperimen 8).
3. Mega-cap only equal weight: mean lebih tinggi, variansi jauh lebih tinggi;
   diuji sebagai pembanding (eksperimen 9).
4. Full exposure / konsentrasi 1-2 nama: ditolak di muka — penalti gamma=10
   membuat MPPM hampir pasti negatif; SPY 100% buy-hold tetap dihitung sebagai
   referensi (eksperimen 1).
5. Market timing / sinyal teknikal: ditolak — 5 hari, tanpa edge terukur,
   risiko overfit; pelajaran Solana probe.

## Plan
1. Eksperimen terukur (<= 10): data harian publik Yahoo chart API, 8 simbol,
   ~3 tahun; jendela 5-hari bergulir; MPPM gamma=10 annualized dari 5 return
   harian portofolio; median/p10/worst/% jendela MPPM>0 vs hold-cash (0) dan
   SPY buy-hold. Catat `research/RESULTS.md` + `research/experiments.jsonl`.
2. Pilih konfigurasi robust (median tinggi, p10/worst tidak hancur, % > 0
   tinggi). Bila semua kalah dari hold-cash secara median, pilih exposure
   terkecil yang tetap menghasilkan >= 10 fills dan nyatakan jujur.
3. TDD: tulis tests dulu (sizing, tagging, nonce, tranche plan, MPPM), merah,
   lalu implementasi `bot.py`, `bind.py`, `main.py` stdlib-only sampai hijau.
4. Avatar PNG orisinal <= 512 KiB, README 3 badge, LICENSE MIT, .gitignore.
5. git init + commit + repo GitHub publik + About/topics. Ledger BUILDING.
6. BUILD tidak membuat akun, tidak order, tidak submit, tidak bundle.
   Operator: bind PREDICTED.json, bundle+usage, gate, submit, jalankan bot.

## Acceptance matrix
| Requirement | Cara membuktikan | Status |
|---|---|---|
| MPPM > 0 peluang maksimal, exposure teruji | eksperimen jendela 5-hari, RESULTS.md | done |
| >= 10 fills stock | tranche plan total buy fills >= 12 (tes) | done |
| >= 80% order tagged mf1.<commit8>.<n> | semua order bot+flatten tagged (tes) | done |
| out_of_class / pre_window fills = 0 | bot hanya stock, guard jam NYSE, operator jalankan di jendela | done |
| main.py copy PREDICTED.json -> /output | tes offline tmp dir | done |
| PREDICTED.json placeholder valid | json.load tes | done |
| bot dry-run tanpa order | tes + jalankan manual | done |
| bind nonce benar | tes vektor nonce | done |
| avatar <= 512 KiB | ls -l | done |
| tanpa rahasia di repo | .gitignore + grep sebelum commit | done |
