# Rex Forex Scanner

Bot Telegram scanner forex multi-timeframe — analisa 6 pilar transparan (teknikal,
makro, berita, kalender ekonomi, posisi institusional/COT, korelasi & kekuatan
mata uang) + verdict AI. Full button, ID/EN, chart dark-theme.

> ⚠️ **Disclaimer.** Semua output bersifat edukasi/analisa, **bukan financial
> advice**. Tidak ada sistem yang bisa memprediksi harga dengan akurasi 100%.
> Bot ini memberi *skor keyakinan + alasan transparan*, bukan jaminan profit.

---

## Fitur

| Menu | Isi |
|---|---|
| 🔍 Scan Pair | Analisa lengkap 1 pair: bias, confidence %, skor 6 pilar, Entry/SL/TP, risk flags, verdict AI |
| 📡 Signal Scanner | Ranking semua pair (Top Confidence / Bullish / Bearish / Semua) |
| 💪 Currency Strength | Kekuatan 8 mata uang utama dari H4 |
| 📅 Kalender Ekonomi | Event high-impact 72 jam (ForexFactory) |
| 📰 Berita & Sentimen | RSS ForexLive/FXStreet/Investing/DailyFX + opsi GNews |
| 🧮 Tools | Position size, pip value, korelasi pair, sesi pasar |
| ⭐ Watchlist | Harga live + perubahan %, tap untuk analisa/analisa |
| 🔔 Price Alert | Notif otomatis saat harga menyentuh target |
| 📊 Track Record | Akurasi nyata bot: win rate, jumlah win/loss, rata-rata gerak |
| 🤖 AI Analyst | Tanya bebas (DeepSeek) |
| ⚙️ Pengaturan | Bahasa ID/EN, TF default |
| 🛠 Admin (`/admin`) | Kelola API key dari dalam bot + status key |

**Timeframe:** M15 · H1 · H4 · D1 · W1
**Pair:** Majors · Minors · Exotics · Logam (XAU/XAG/XPT) · Indeks (US30, NAS100, SPX500, GER40, dll)

---

## Konfigurasi — pakai `config.json` (TANPA .env)

Semua pengaturan ada di satu file **`config.json`** di root proyek. Saat pertama
kali dijalankan, file ini otomatis dibuat dari `config.example.json`.

```json
{
  "bot_token": "TOKEN_DARI_BOTFATHER",
  "admin_ids": [123456789],

  "deepseek": {
    "api_keys": ["sk-xxx", "sk-yyy"],
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-chat"
  },

  "twelvedata": {
    "api_keys": ["key1", "key2", "key3"],
    "rpm_per_key": 8
  },

  "optional_keys": {
    "cryptopanic": "",
    "finnhub": "",
    "gnews": "",
    "newsapi": ""
  },

  "behavior": {
    "default_lang": "id",
    "alert_interval": 60,
    "scan_cache_ttl": 300,
    "news_cache_ttl": 600
  },

  "http_proxy": ""
}
```

- `admin_ids` → user ID Telegram Anda (dapat dari @userinfobot) supaya bisa buka `/admin`.
- `twelvedata.api_keys` / `deepseek.api_keys` → **boleh banyak**, dipisah sebagai list.
  Bot merotasi key, otomatis cooldown key yang kena rate-limit, dan pakai key sehat lain.
- Key juga bisa ditambah **tanpa edit file**, lewat `/admin` di dalam bot (tersimpan otomatis ke `config.json`).

### Sumber data

| Data | Sumber | Key? |
|---|---|---|
| OHLC / harga | Twelve Data | Ya (gratis) |
| OHLC fallback | Yahoo Finance | Tidak |
| Konsensus harga | Twelve Data + Yahoo (median + deteksi divergensi) | — |
| Kalender ekonomi | ForexFactory JSON | Tidak |
| Berita | RSS (ForexLive, FXStreet, …) | Tidak (GNews/NewsAPI opsional) |
| Posisi institusi (COT) | CFTC public | Tidak |
| AI | DeepSeek `deepseek-chat` | Ya |

Tanpa Twelve Data, bot tetap jalan via Yahoo (lebih rapuh). Tanpa DeepSeek, analisa
tetap jalan tanpa verdict AI. Key banyak = hilangkan batas rate-limit (bukan
menaikkan akurasi ajaib — akurasi dari variasi sumber + konsensus + logika).

---

## Setup

### 1. Dapatkan token & key (semua gratis)
1. **Bot token** — chat @BotFather → `/newbot` → simpan token.
2. **Twelve Data key** — https://twelvedata.com (free: 800 req/hari, 8/menit). Boleh daftar beberapa akun untuk pool.
3. **DeepSeek key** — https://platform.deepseek.com (opsional, disarankan).
4. **User ID** — @userinfobot (untuk `admin_ids`).

### 2. Isi `config.json`
Edit `config.json`: isi `bot_token`, `admin_ids`, `twelvedata.api_keys`,
`deepseek.api_keys`. Simpan.

### 3. Jalankan — pilihan A: Docker (disarankan)
```bash
docker compose up -d --build
docker compose logs -f
```
`docker-compose.yml` sudah me-mount `config.json` dan `rex.db` dari host.

### 3. Jalankan — pilihan B: lokal
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

> Butuh Python 3.10+. Chart pakai Pillow (font DejaVu disarankan; Debian:
> `apt install fonts-dejavu-core`).

---

## Deploy di VPS (ringkas)
```bash
apt update && apt install -y docker.io docker-compose-plugin
git clone <repo-anda> rex-forex-scanner && cd rex-forex-scanner
cp config.example.json config.json && nano config.json   # isi token, admin, key
docker compose up -d --build
```
Bot auto-restart (`restart: unless-stopped`). Log: `docker compose logs -f`.

---

## Cara kerja analisa (transparan)

| Pilar | Bobot | Metode |
|---|---|---|
| 📊 Teknikal Multi-TF | 30% | EMA20/50/200, RSI, MACD, Bollinger, ATR, S/R, pola candle, slope; digabung per-TF (W1/D1/H4/H1/M15) |
| 🏦 Makro & Fundamental | 20% | Event bank sentral & data ekonomi relevan |
| 📰 Berita & Sentimen | 20% | Berita relevan + keyword sentiment; AI merangkum narasi |
| 📅 Kalender Ekonomi | 15% | Kepadatan & kedekatan event high-impact |
| 🐋 Posisi & Sentimen | 10% | COT (asset manager + leveraged money) ± retail contrarian |
| 🔗 Korelasi & Kekuatan | 5% | Currency strength dari H4 |

**Confidence %** = rata-rata pilar berbobot (60%) + tingkat kesepakatan antar
timeframe (40%). Entry/SL/TP dari ATR D1 (SL 1.5×ATR, TP 3×ATR). Risk flags
menandai konfluensi lemah, event mendekat, divergensi data antar sumber, dsb.

---

## Struktur
```
main.py                 entrypoint, polling + alert loop
config.json             semua konfigurasi (tanpa .env)
core/                   config, keypool, cache, http, db, pairs, i18n
services/               prices, calendar, news, sentiment (COT), ai
analysis/               indicators, technical, engine (scoring + report)
bot/                    handlers, admin, keyboards, states, tasks
utils/charts.py         chart PNG, sparkline, progress bar
```

## Troubleshooting
- **Data kosong** → Twelve Data limit/error; bot otomatis fallback ke Yahoo. Isi pool key untuk hasil stabil.
- **AI tidak aktif** → isi `deepseek.api_keys` (via config atau `/admin`). Tanpa AI, analisa tetap jalan.
- **Chart error** → pastikan paket font terpasang (`fonts-dejavu-core`).
- **Kalender kosong** → endpoint ForexFactory publik kadang 404; bot tetap jalan tanpa risiko kalender.
