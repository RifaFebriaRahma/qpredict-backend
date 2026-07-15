import joblib
import os
import pandas as pd
import numpy as np
from datetime import datetime

# 1. Setting Path yang Benar
# BASE_DIR akan merujuk ke folder 'app/services'
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Kita naik 2 tingkat ke folder root 'backend_qpredict', lalu masuk ke folder 'models'
# Pastikan nama folder kamu 'models' (pakai s) dan nama file sesuai hasil training tadi
MODEL_PATH = os.path.join(BASE_DIR, "../../models/model_antrean_rf.pkl")

# Load model dengan proteksi error
try:
    model = joblib.load(MODEL_PATH)
    print(f"✅ Model AI berhasil dimuat dari: {MODEL_PATH}")
except Exception as e:
    print(f"❌ GAGAL memuat model: {e}")
    model = None

def predict_waiting_time(seksi_id: int, jumlah_antrean: int):
    """
    Fungsi untuk memprediksi waktu tunggu.
    Input: seksi_id (0 atau 1), jumlah_antrean (angka)
    """
    if model is None:
        return "Error: Model tidak tersedia"

    # Ambil waktu saat ini secara otomatis
    now = datetime.now()
    hari_angka = now.weekday() # 0=Senin, 6=Minggu
    jam = now.hour

    # 2. Siapkan Data sesuai format training: [hari_angka, jam, seksi_encoded]
    # Kita tidak perlu get_dummies karena data kita sudah angka (LabelEncoded)
    input_features = np.array([[hari_angka, jam, seksi_id]])

    # 3. Prediksi durasi per satu layanan
    prediksi_per_orang = model.predict(input_features)[0]

    # 4. Hitung Total Waktu Tunggu (Real-time)
    # Rumus: Waktu 1 orang * (orang di depan + diri sendiri)
    total_estimasi = prediksi_per_orang * (jumlah_antrean + 1)

    return round(float(total_estimasi), 2)