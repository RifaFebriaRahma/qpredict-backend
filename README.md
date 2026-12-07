# QPredict Backend

Layanan *backend* untuk sistem **QPredict** (Sistem Prediksi Real-Time Waktu Tunggu Antrean Layanan Administrasi), menangani autentikasi, pengelolaan data antrean, skema data, serta logika prediksi waktu tunggu.

## Fitur & Komponen Utama
- **API & Routing Aplikasi:** Titik masuk utama (`main.py`, `app.py`) dan pengaturan rute autentikasi (`auth_routes.py`, `auth_utils.py`).
- **Pemodelan Data & Skema:** Definisi struktur data dan validasi (`models.py`, `schemas.py`, `database.py`, serta folder `app/` dan `models/`).
- **Prediksi & Riset Data:** Dukungan pemrosesan/prediksi waktu tunggu antrean dan eksperimen data (`data_research/`).
- **Utilitas & Konfigurasi:** Pengaturan aplikasi (`config.py`) serta skrip utilitas (`fix_password.py`).

## Teknologi yang Digunakan
- **Bahasa & Runtime:** Python (serta komponen pendukung pada `requirements.txt` / konfigurasi proyek)
- **Basis Data & Penyimpanan:** Konfigurasi basis data pada `database.py` / skema proyek

## Struktur Direktori & Berkas Utama
- `main.py` & `app.py` — Titik masuk utama aplikasi backend.
- `auth_routes.py` & `auth_utils.py` — Pengelolaan rute dan utilitas autentikasi.
- `models.py`, `schemas.py`, & `database.py` — Model, skema, dan koneksi basis data.
- `config.py` — Konfigurasi aplikasi.
- `data_research/` — Berkas/skrip terkait data dan pemodelan prediksi.
- `requirements.txt` — Daftar dependensi Python.

## Catatan Keamanan & Konfigurasi Lokal
- Jangan menyimpan *secret key*, *password*, kredensial basis data produksi, maupun data sensitif/pribadi ke dalam repositori publik.
- Siapkan *virtual environment* Python secara lokal, pasang dependensi dari `requirements.txt`, dan sesuaikan variabel/konfigurasi lingkungan sebelum menjalankan aplikasi.
