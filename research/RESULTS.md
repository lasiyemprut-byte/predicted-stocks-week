# Hasil eksperimen — predicted-stocks-week-01

Metode: `research/simulate.py` (stdlib). Data harian adjclose publik Yahoo chart
API, 8 simbol (SPY/QQQ/AAPL/MSFT/NVDA/AMZN/GOOGL/META), 749 return harian
selaras 2023-12-27 s.d. 2026-12-21, 745 jendela bergulir 5 hari trading.
Metrik per jendela: MPPM gamma=10 annualized 252 dari 5 return harian
portofolio, `252/(1-10) * ln(mean((1+r)^-9))`. Hold-cash = 0 di semua jendela.
Entry staged: fraksi gross aktif per hari [0.60, 0.86, 1.00, 1.00, 1.00]
(beli di open sesi 1-3, flatten dekat close sesi 5). Basket: SPY 25%, QQQ 20%,
AAPL/MSFT/NVDA/AMZN 10% masing-masing, GOOGL/META 7.5% masing-masing
(dari gross terinvestasi). Log mentah: `research/experiments.jsonl`.

| # | Konfigurasi | Median | Mean | p10 | Worst | % jendela MPPM>0 |
|---|---|---|---|---|---|---|
| E1 | SPY 100% buy-hold (referensi) | +0.1643 | +0.0531 | -1.2315 | -6.9585 | 57.2% |
| E2 | Basket staged gross 15% | +0.0401 | +0.0268 | -0.2258 | -0.9307 | 60.3% |
| E3 | Basket staged gross 25% | +0.0638 | +0.0408 | -0.3801 | -1.5748 | 59.7% |
| E4 | Basket staged gross 35% | +0.0865 | +0.0516 | -0.5353 | -2.2382 | 59.6% |
| E5 | Basket staged gross 50% | +0.1173 | +0.0619 | -0.7797 | -3.2701 | 58.8% |
| E6 | Basket staged 25% + stop -2% | +0.0638 | +0.0394 | -0.3818 | -1.4206 | 59.6% |
| E7 | Basket staged 35% + stop -2% | +0.0865 | +0.0462 | -0.5451 | -2.0338 | 59.6% |
| E8 | ETF-only (SPY60/QQQ40) staged 25% | +0.0555 | +0.0316 | -0.2979 | -1.5217 | 58.3% |
| E9 | Mega-only equal staged 25% | +0.0800 | +0.0473 | -0.4500 | -1.5896 | 58.5% |
| E10 | Basket flat (tanpa staging) 25% | +0.0637 | +0.0443 | -0.4143 | -1.6674 | 58.3% |
| — | Hold-cash | 0 | 0 | 0 | 0 | 0% (tidak pernah > 0) |

## Bacaan jujur
- Semua konfigurasi basket median dan mean MPPM positif di sampel ini, tetapi
  sampel 2024-2026 adalah rezim bull; angka absolutnya optimistis dan jendela
  bergulir saling tumpang tindih (bukan 745 observasi independen). Yang lebih
  bisa dipercaya adalah perbandingan antar-konfigurasi, bukan levelnya.
- Exposure lebih besar menaikkan median/mean tetapi menurunkan peluang
  MPPM > 0 dan memperburuk ekor (p10/worst). Dari 15% ke 35%, peluang > 0
  hanya turun 60.3% → 59.6% sementara median naik lebih dari 2x; ke 50%
  peluang turun lagi dan worst memburuk tajam.
- Basket campuran mengalahkan ETF-only dan mega-only pada peluang > 0
  (59.7% vs 58.3%/58.5% di gross 25%): diversifikasi bekerja.
- Staging mengalahkan flat pada peluang > 0 dan p10 (59.7% vs 58.3%,
  -0.380 vs -0.414) dengan median sama; staging juga yang menghasilkan
  >= 10 fills secara alami.
- Stop-loss portofolio -2% tidak mengubah median/peluang > 0, sedikit
  menurunkan mean (mengunci rugi sebelum rebound di sebagian jendela), tetapi
  memperbaiki worst case (-2.24 → -2.03 di gross 35%). Simulasi stop keluar di
  close pemicu; eksekusi live di open berikutnya bisa sedikit lebih buruk.
- Tidak ada biaya/slippage/spread di simulasi; notional kecil dan instrumen
  sangat likuid, tetapi fill live bisa lebih buruk dari adjclose.
- Minggu Natal: volume tipis, 24 Des early close; perilaku bisa beda dari
  jendela historis biasa.

## Konfigurasi terpilih (E7)
**Basket staged, gross exposure 35% equity (65% cash), stop-loss portofolio
-2% dari equity awal race, flatten sesi 5.**
Bobot dari gross: SPY 25, QQQ 20, AAPL 10, MSFT 10, NVDA 10, AMZN 10,
GOOGL 7.5, META 7.5 (%). Tranche: sesi 1 beli 60% tiap posisi (8 order),
sesi 2 top-up SPY/QQQ/AAPL/MSFT ke 100% (4 order), sesi 3 top-up
NVDA/AMZN/GOOGL/META ke 100% (4 order) = 16 buy fills terencana;
sesi 4 hanya guard; sesi 5 flatten semua posisi stock (<= 8 sell fills).
Alasan: median MPPM +0.0865 dan peluang > 0 59.6% di sampel (vs hold-cash 0
yang tidak pernah lolos syarat paid), ekor terpotong stop, tetap mayoritas
cash sesuai brief konservatif. Ini bukan jaminan MPPM > 0 di minggu race:
di minggu turun, long-only sekecil apa pun cenderung negatif.
