from datetime import datetime
import os
import joblib
import pandas as pd
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware 
from pydantic import BaseModel
from sqlalchemy import text, func
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.staticfiles import StaticFiles
from typing import Optional
from sqlalchemy.orm import Session, joinedload
import bcrypt
import pytz
from pydantic import BaseModel
# Import local modules
import models
from database import get_db, engine
from auth_routes import router as auth_router, get_current_user, get_current_admin, hash_password 
# Sesuaikan dengan kelas yang ada di schemas.py Anda
from schemas import PenggunaCreate as UserCreate, PenggunaUpdate as UserUpdate, AntreanCreate, PetugasCreate
from models import Pengguna
from sqlalchemy.orm import joinedload

# Fungsi Hash Password
def get_password_hash(password):
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode('utf-8')

def verify_password(plain_password, hashed_password):
    password_byte = plain_password.encode('utf-8')
    hashed_byte = hashed_password.encode('utf-8')
    return bcrypt.checkpw(password_byte, hashed_byte)

def normalize_status(status_raw):
    if not status_raw: return "Menunggu"
    s = status_raw.strip().lower()
    if s in ["sedang di proses", "diproses", "dipanggil"]: return "Diproses"
    if s == "selesai": return "Selesai"
    return "Menunggu"

# Fungsi Kategorisasi Uraian Kegiatan (Logika Model ML)
def kelompokkan_uraian(teks):
    teks = str(teks).lower()
    if any(x in teks for x in ['reset', 'sso', 'email']):
        return 'Reset Password SSO dan Email Institusi'
    elif any(x in teks for x in ['update', 'verifikasi', 'data']):
        return 'Update dan Verifikasi Data'
    elif any(x in teks for x in ['website', 'domain', 'web']):
        return 'Website dan Domain'
    elif any(x in teks for x in ['server', 'hosting']):
        return 'Server dan Hosting'
    else:
        return 'Lainnya'

# Inisialisasi Database
models.Base.metadata.create_all(bind=engine)
app = FastAPI(title="Q-Predict DTI Unand")
app.include_router(auth_router)

# Middleware CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Atau domain frontend Anda
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], # Pastikan PATCH ada di sini
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory="static"), name="static")

# =====================================================
# LOAD AI MODEL & ALL ENCODERS
# =====================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")

model_rf = None
le_uraian = None
le_staff = None
meta_data = None

try:
    model_rf = joblib.load(os.path.join(MODELS_DIR, "model_final_v2.pkl"))
    le_uraian = joblib.load(os.path.join(MODELS_DIR, "le_uraian.pkl"))
    le_staff = joblib.load(os.path.join(MODELS_DIR, "le_staff.pkl"))
    meta_data = joblib.load(os.path.join(MODELS_DIR, "meta_data_kalkulasi.pkl"))
    print("✅ Semua aset AI Model berhasil dimuat dari folder models!")
except Exception as e:
    print(f"❌ ERROR SAAT MEMUAT ASET MODEL: {e}")

# =====================================================
# SCHEMA & ROUTES
# =====================================================
class AntreanRequest(BaseModel):
    jam_mulai: str      # Format "HH:mm"
    layanan: str        # Nama layanan / uraian kegiatan dari Flutter
    seksi: str          # Nama seksi
    nama_staff: str     # Nama staff yang bertugas menangani

class LoginData(BaseModel):
    email: str
    password: str

class CheckInRequest(BaseModel):
    nomor_antrian: str | None = None
    nomor_antrean: str | None = None
    layanan: str

class SelesaiMobileRequest(BaseModel):
    estimasi_akhir: int

class UpdateSeksiSchema(BaseModel):
    seksi: str          # Nama seksi

class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    password: Optional[str] = None

class ResetPasswordRequest(BaseModel):
    new_password: str

# =====================================================
# ENDPOINTS
# =====================================================

@app.get("/")
def read_root():
    return {"message": "Backend Q-Predict DTI Unand Berhasil Jalan!"}

@app.post("/predict")
def get_prediction(
    data: AntreanRequest, 
    db: Session = Depends(get_db),
    current_user: models.Pengguna = Depends(get_current_user)
):  
    print(f"--- START PREDICT: {data.layanan} | {data.nama_staff} ---")
    if not all([model_rf, le_uraian, le_staff, meta_data]):
        raise HTTPException(status_code=500, detail="Komponen AI belum siap.")

    try:
        jam_saja = int(data.jam_mulai.split(":")[0])
        hari_ini = datetime.now().weekday()
        kategori_bersih = kelompokkan_uraian(data.layanan)
        
        # Encoding
        kategori_encoded = le_uraian.transform([kategori_bersih])[0] if kategori_bersih in le_uraian.classes_ else 0
        staff_encoded = le_staff.transform([data.nama_staff.lower().strip()])[0] if data.nama_staff.lower().strip() in le_staff.classes_ else 0

        # Ambil rata-rata dari metadata (pastikan training menyimpan kunci ini)
        dict_rata_staff = meta_data.get('dict_rata_staff', {})
        dict_rata_kategori = meta_data.get('dict_rata_kategori', {})
        rata_staff = dict_rata_staff.get(staff_encoded, 10.0)
        rata_kategori = dict_rata_kategori.get(kategori_encoded, 10.0)
        rata_durasi_hari = dict_rata_kategori.get(kategori_encoded, 10.0)
        
        staff_kat_inter = staff_encoded * (kategori_encoded + 1)

        # Query Antrean
        tz_jakarta = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini_str = datetime.now(tz_jakarta).strftime("%Y-%m-%d")
        jumlah_antrean = db.query(models.Antrean)\
            .join(models.Layanan)\
            .filter(models.Layanan.seksi == str(data.seksi)) \
            .filter(func.lower(models.Antrean.status).in_(["menunggu", "diproses"]))\
            .filter(func.to_char(models.Antrean.created_at, "YYYY-MM-DD") == tanggal_hari_ini_str)\
            .count()

        # Input untuk Model
        features_names = ['hari', 'jam_mulai', 'is_jam_sibuk', 'staff_n', 
                          'kategori_n', 'staff_kat_inter', 'beban_kerja', 'rata_durasi_hari', 
                          'rata_staff', 'rata_kategori']
        
        features_df = pd.DataFrame([{
            "hari": hari_ini, "jam_mulai": jam_saja,
            "is_jam_sibuk": 1 if 9 <= jam_saja <= 11 else 0, "staff_n": staff_encoded,
            "kategori_n": kategori_encoded, "staff_kat_inter": staff_kat_inter,
            "beban_kerja": jumlah_antrean, "rata_durasi_hari": rata_durasi_hari,
            "rata_staff": rata_staff, "rata_kategori": rata_kategori
        }], columns=features_names)

        # DEBUG: Cetak fitur yang dikirim ke model
        print(f"DEBUG FEATURES SENT TO MODEL: {features_df.to_dict('records')}")
        
        prediction = model_rf.predict(features_df)
        durasi_per_orang = float(prediction[0])
        
        # DEBUG: Cetak hasil prediksi model
        print(f"DEBUG PREDICTION RESULT (durasi_per_orang): {durasi_per_orang}")

        # LOGIKA PERBAIKAN: Hitung untuk orang yang baru mengantre (jumlah + 1)
        total_menit = durasi_per_orang * jumlah_antrean

        return {
            "status": "success",
            "estimasi_durasi": round(total_menit, 2),
            "durasi_per_orang": round(durasi_per_orang, 2),    
            "jumlah_antrean": jumlah_antrean,  
            "kategori_terdeteksi": kategori_bersih,
            "username": current_user.nama,
            "satuan": "menit"
        }
    
    except Exception as e:
        print(f"ERROR PREDICT: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Gagal menghitung prediksi: {str(e)}")
    
@app.get("/antrean/count-layanan/{layanan_id}")
async def get_count_layanan(layanan_id: int, db: Session = Depends(get_db)):
    try:
        jakarta_tz = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini = datetime.now(jakarta_tz).date()
        
        # Filter berdasarkan layanan_id yang spesifik
        count = db.query(models.Antrean)\
                  .filter(models.Antrean.layanan_id == layanan_id)\
                  .filter(func.date(models.Antrean.created_at) == tanggal_hari_ini)\
                  .count()
        
        return {"count": count}
    except Exception as e:
        # Menghindari crash jika ada error database
        print(f"Error count-layanan: {e}")
        return {"count": 0}
    
@app.get("/antrean/count/{layanan}")
async def get_antrean_count(layanan: str, db: Session = Depends(get_db)):
    try:
        jakarta_tz = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini = datetime.now(jakarta_tz).date()
        
        count = db.query(models.Antrean)\
          .join(models.Layanan)\
          .filter(models.Layanan.nama_layanan == layanan)\
          .filter(models.Antrean.status.in_(["Menunggu", "Diproses", "Sedang di Proses", "Dipanggil"]))\
          .filter(func.date(models.Antrean.created_at) == tanggal_hari_ini)\
          .count()
        
        return {"count": count}
    except Exception as e:
        return {"count": 0}

@app.delete("/api/admin/user/{user_id}")
def delete_user(
    user_id: int, 
    db: Session = Depends(get_db), 
    admin: models.Pegawai = Depends(get_current_admin)
):
    # 1. Coba cari di tabel Pegawai (karena ini halaman Manajemen Petugas)
    user = db.query(models.Pegawai).filter(models.Pegawai.id == user_id).first()
    
    # 2. Jika tidak ada di Pegawai, cari di tabel Pengguna (untuk user biasa)
    if not user:
        user = db.query(models.Pengguna).filter(models.Pengguna.id == user_id).first()
    
    # 3. Jika di kedua tabel tidak ditemukan
    if not user:
        raise HTTPException(status_code=404, detail="User tidak ditemukan")
    
    # 4. Hapus user
    db.delete(user)
    db.commit()
    
    return {"message": "User berhasil dihapus"}
    
# =====================================================
# REVISI ENDPOINT DASHBOARD VUE: MAPPING DATA SECARA DINAMIS (FIXED)
# =====================================================

@app.get("/api/dashboard/antrian-hari-ini")
def get_antrian_hari_ini(
    db: Session = Depends(get_db), 
    current_user: models.Pegawai = Depends(get_current_user)
):
    try:
        # 1. Tentukan timezone
        jakarta_tz = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini = datetime.now(jakarta_tz).date()
        
        # 2. Query dasar (Menggunakan joinedload untuk performa)
        query = db.query(models.Antrean)\
            .options(joinedload(models.Antrean.layanan))\
            .filter(func.date(models.Antrean.created_at) == tanggal_hari_ini)\
            .filter(models.Antrean.status != 'Batal')

        # 3. LOGIKA FILTER DINAMIS:
        # Jika bukan admin, kita batasi antrean hanya untuk layanan petugas tersebut.
        # Jika admin, dia akan melewati filter ini sehingga menampilkan SEMUA data.
        if current_user.role != "admin":
            if not current_user.layanan_id:
                return [] # Petugas harus memiliki layanan_id untuk melihat data
            query = query.filter(models.Antrean.layanan_id == current_user.layanan_id)
        
        # 4. Eksekusi query
        antrean_list = query.order_by(models.Antrean.id.asc()).all()
        
        # 5. Mapping Data ke format yang dimengerti Frontend (Vue.js)
        result = []
        for item in antrean_list:
            status_raw = item.status.strip().lower() if item.status else "menunggu"
            
            # Normalisasi Status
            if status_raw in ["sedang di proses", "diproses", "dipanggil", "sedang diproses"]:
                status_clean = "Diproses"
            elif status_raw in ["selesai"]:
                status_clean = "Selesai"
            else:
                status_clean = "Menunggu"

            # Ambil detail nama (Relasi manual untuk keamanan)
            nama_user = "Umum"
            if item.pengguna_id:
                user_data = db.query(models.Pengguna).filter(models.Pengguna.id == item.pengguna_id).first()
                if user_data:
                    nama_user = user_data.nama

            nama_petugas_proses = "Belum Diproses"
            if item.pegawai_id:
                petugas_db = db.query(models.Pegawai).filter(models.Pegawai.id == item.pegawai_id).first()
                if petugas_db:
                    nama_petugas_proses = petugas_db.nama

            result.append({
                "id": item.id,
                "nomor_antrean": item.nomor_antrean,
                "nama_pengguna": nama_user,
                "layanan": item.layanan.nama_layanan if item.layanan else "Umum",
                "layanan_id": item.layanan_id,
                "seksi": item.layanan.seksi if item.layanan else "-",
                "waktu_ambil": item.created_at.strftime("%H.%M") if item.created_at else "-",
                "waktu_panggil": item.waktu_panggil.isoformat() if item.waktu_panggil else None,
                "nama_petugas": nama_petugas_proses, 
                "status": status_clean
            })
            
        return result

    except Exception as e:
        print(f"CRITICAL ERROR on get_antrian_hari_ini: {str(e)}")
        raise HTTPException(status_code=500, detail="Gagal mengambil daftar antrian.")
    
# =====================================================
# SINKRONISASI KLASTER OPERASIONAL: PANGGIL NEXT (FIXED)
# =====================================================

@app.post("/api/petugas/antrean/panggil-next")
async def panggil_antrean_berikutnya(
    db: Session = Depends(get_db),
    current_user: models.Pegawai = Depends(get_current_user)
):
    # 1. Validasi Akses Role
    if current_user.role not in ["petugas", "admin"]:
        raise HTTPException(status_code=403, detail="Akses ditolak.")

    # 2. Validasi apakah petugas sudah memiliki layanan_id
    if not current_user.layanan_id:
        raise HTTPException(status_code=400, detail="Akun petugas ini belum dikaitkan dengan layanan manapun.")
    
    # 3. Pengaturan Waktu Jakarta
    jakarta_tz = pytz.timezone("Asia/Jakarta")
    waktu_sekarang_tz = datetime.now(jakarta_tz)
    start_of_day = waktu_sekarang_tz.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)

    # 4. Ambil antrean "Menunggu" SESUAI layanan_id petugas
    # Kita filter langsung berdasarkan layanan_id agar presisi
    antrean_berikutnya = db.query(models.Antrean).filter(
        models.Antrean.status.ilike("Menunggu"), 
        models.Antrean.layanan_id == current_user.layanan_id, # Filter presisi berdasarkan ID layanan
        models.Antrean.created_at >= start_of_day
    ).order_by(models.Antrean.id.asc()).first()

    if not antrean_berikutnya:
        return {
            "status": "empty",
            "message": "Tidak ada antrean yang menunggu untuk layanan ini.",
            "id": None
        }

    # 5. Update Status ke Database
    try:
        antrean_berikutnya.status = 'DIPROSES'
        antrean_berikutnya.waktu_panggil = waktu_sekarang_tz.replace(tzinfo=None)
        antrean_berikutnya.pegawai_id = current_user.id
        
        # Update informasi petugas
        # if hasattr(antrean_berikutnya, 'nama_petugas'):
        #     antrean_berikutnya.nama_petugas = current_user.nama 
        # if hasattr(antrean_berikutnya, 'petugas_id'):
        #     antrean_berikutnya.petugas_id = current_user.id
        
        db.commit()
        db.refresh(antrean_berikutnya)
        
        # Mengambil nama layanan untuk respons
        # nama_layanan = "Layanan Terkait"
        # if hasattr(antrean_berikutnya, 'layanan') and antrean_berikutnya.layanan:
        #     nama_layanan = getattr(antrean_berikutnya.layanan, 'nama_layanan', str(antrean_berikutnya.layanan))

        return {
            "status": "success",
            "id": antrean_berikutnya.id, 
            "no_antrian": antrean_berikutnya.nomor_antrean,
            "layanan": antrean_berikutnya.layanan.nama_layanan if antrean_berikutnya.layanan else "Layanan",
            "waktu_panggil": waktu_sekarang_tz.isoformat()
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Gagal memperbarui data: {str(e)}")
    
@app.put("/api/petugas/antrean/{antrean_id}/selesai")
async def proses_selesai_antrean(
    antrean_id: int, 
    db: Session = Depends(get_db),
    current_user: models.Pegawai = Depends(get_current_user)
):
    # if current_user.role not in ["petugas", "admin"]:
    #     raise HTTPException(status_code=403, detail="Akses ditolak.")

    antrean = db.query(models.Antrean).filter(models.Antrean.id == antrean_id).first()
    if not antrean:
        raise HTTPException(status_code=404, detail="Antrean tidak ditemukan.")

    try:
        # jakarta_tz = pytz.timezone("Asia/Jakarta")
        antrean.status = 'Selesai'
        antrean.waktu_selesai = datetime.now(pytz.timezone("Asia/Jakarta"))
        antrean.pegawai_id = current_user.id
        
        db.commit()
        return {"status": "success", "message": "Pelayanan selesai."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/petugas/antrean/{antrean_id}/batal-petugas")
async def proses_batal_antrean(
    antrean_id: int, 
    db: Session = Depends(get_db),
    current_user: models.Pegawai = Depends(get_current_user)
):
    if current_user.role not in ["petugas", "admin"]:
        raise HTTPException(status_code=403, detail="Akses ditolak.")

    # Ambil data antrean
    antrean = db.query(models.Antrean).filter(models.Antrean.id == antrean_id).first()
    if not antrean:
        raise HTTPException(status_code=404, detail="Antrean tidak ditemukan.")

    try:
        # Gunakan string status yang seragam: 'Batal'
        antrean.status = 'Batal'
        
        # PERBAIKAN: Jangan isi waktu_selesai jika batal, atau set ke None
        antrean.waktu_selesai = None 
        
        # Opsional: Jika Anda juga memiliki kolom waktu_panggil, set ke None juga
        # if hasattr(antrean, 'waktu_panggil'):
        antrean.waktu_panggil = None
        antrean.pegawai_id = None
        
        db.commit()
        db.refresh(antrean)

        # Log untuk debugging di terminal backend
        # print(f"DEBUG: Antrean ID {antrean_id} berhasil diubah statusnya menjadi: {antrean.status}")
        print(f"DEBUG: Antrean ID {antrean_id} dibatalkan oleh {current_user.nama}")
        
        return {"status": "success", "message": "Antrean dibatalkan."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Terjadi kesalahan: {str(e)}")
    
# =====================================================
# ENDPOINTS DASHBOARD VUE
# =====================================================

@app.get("/api/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db)):
    try:
        jakarta_tz = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini = datetime.now(jakarta_tz).date()
        
        # Ambil semua antrian hari ini
        semua_antrian = db.query(models.Antrean).filter(
            func.date(models.Antrean.created_at) == tanggal_hari_ini
        ).all()
        
        # Hitung secara manual untuk menghindari masalah filter database (case-sensitivity)
        total_antrian = 0
        antrian_menunggu = 0
        antrian_dilayani = 0
        
        for a in semua_antrian:
            if a.status and a.status.lower() != 'batal':
                total_antrian += 1
            
            # Gunakan .lower() untuk pengecekan aman
            if a.status and a.status.lower() == "menunggu":
                antrian_menunggu += 1
            elif a.status and a.status.lower() in ["diproses", "sedang dilayani", "dipanggil"]:
                antrian_dilayani += 1
        
        return {
            "total_antrian": total_antrian,
            "antrian_menunggu": antrian_menunggu,
            "antrian_dilayani": antrian_dilayani
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal mengambil statistik: {str(e)}")
    
# =====================================================
# REVISI ENDPOINT DASHBOARD VUE: MAPPING DATA SECARA DINAMIS
# =====================================================

@app.get("/api/dashboard/antrian-hari-ini-semua")
def get_antrian_hari_ini(db: Session = Depends(get_db)):
    try:
        jakarta_tz = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini = datetime.now(jakarta_tz).date()
        
        antrean_list = db.query(models.Antrean)\
            .options(joinedload(models.Antrean.layanan))\
            .filter(func.date(models.Antrean.created_at) == tanggal_hari_ini)\
            .order_by(models.Antrean.id.asc())\
            .all()
        
        result = []
        for item in antrean_list:
            status_raw = item.status.strip().lower() if item.status else "menunggu"
            
            if status_raw in ["sedang di proses", "diproses", "dipanggil", "sedang dilayani"]:
                status_clean = "Diproses"
            elif status_raw in ["selesai"]:
                status_clean = "Selesai"
            # TAMBAHKAN KONDISI INI:
            elif status_raw in ["batal", "dibatalkan"]:
                status_clean = "Batal"
            else:
                status_clean = "Menunggu"

            waktu_raw = item.created_at if hasattr(item, 'created_at') else None
            waktu_format = waktu_raw.strftime("%H.%M") if waktu_raw else datetime.now(jakarta_tz).strftime("%H.%M")
            estimasi_menit = getattr(item, 'estimasi', 0) or 0
            
            nama_user = "Umum"
            if item.pengguna_id:
                user_data = db.query(models.Pengguna).filter(models.Pengguna.id == item.pengguna_id).first()
                if user_data:
                    nama_user = user_data.nama

            # PERBAIKAN: Ambil nama petugas langsung dari database lewat relasi ID petugas yang menangani,
            # Bukan menebak manual lewat kata kunci string teks layanan lagi.
            nama_petugas_proses = "Belum Diproses"
            if item.pegawai_id:
                petugas_db = db.query(models.Pegawai).filter(models.Pegawai.id == item.pegawai_id).first()
                if petugas_db:
                    nama_petugas_proses = petugas_db.nama

            waktu_panggil_iso = None
            if hasattr(item, 'waktu_panggil') and item.waktu_panggil:
                if status_clean == "Diproses":
                    waktu_panggil_iso = item.waktu_panggil.isoformat()

            result.append({
                "id": item.id,
                "no_antrian": item.nomor_antrean,
                "nama_pengguna": nama_user,
                "layanan": item.layanan.nama_layanan if item.layanan else "Umum", # Ambil string nama
                "layanan_id": item.layanan_id, # TAMBAHKAN INI agar frontend bisa filter
                "seksi": item.layanan.seksi if item.layanan else "-",
                "waktu_ambil": waktu_format,
                "waktu_panggil": waktu_panggil_iso,
                "nama_petugas": nama_petugas_proses, 
                "status": status_clean
            })
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal mengambil daftar antrian: {str(e)}")
    
@app.get("/antrean/riwayat")
def get_antrian_riwayat(
    db: Session = Depends(get_db),
    current_user: models.Pengguna = Depends(get_current_user) # Pastikan tipe datanya models.Pengguna
):
    try:
        antrean_list = db.query(models.Antrean)\
            .filter(models.Antrean.pengguna_id == current_user.id)\
            .order_by(models.Antrean.created_at.desc())\
            .all()
        
        result = []
        for item in antrean_list:
            # 1. Format Waktu
            created_at = item.created_at
            waktu_format = created_at.strftime("%H.%M") if created_at else "-"
            created_at_str = created_at.strftime("%Y-%m-%d %H:%M:%S") if created_at else None
            
            # 2. Ambil data Layanan dengan aman
            nama_layanan = item.layanan.nama_layanan if item.layanan else "Umum"
            nama_seksi = item.layanan.seksi if item.layanan else "-"

            # 3. Ambil Nama Petugas dengan aman berdasarkan model Pegawai
            nama_petugas_riwayat = "Petugas DTI"
            if item.pegawai_id:
                # Query langsung ke model Pegawai menggunakan ID dari Antrean
                petugas = db.query(models.Pegawai).filter(models.Pegawai.id == item.pegawai_id).first()
                if petugas:
                    nama_petugas_riwayat = petugas.nama

            # 4. Format Waktu Panggil & Selesai
            waktu_panggil_str = item.waktu_panggil.strftime("%Y-%m-%d %H:%M:%S") if item.waktu_panggil else "-"
            waktu_selesai_str = item.waktu_selesai.strftime("%Y-%m-%d %H:%M:%S") if item.waktu_selesai else "-"

            # 5. Hitung Durasi
            durasi_str = "-"
            if item.waktu_panggil and item.waktu_selesai:
                selisih = item.waktu_selesai - item.waktu_panggil
                durasi_menit = int(selisih.total_seconds() / 60)
                durasi_str = f"{durasi_menit} Menit"

            result.append({
                "id": item.id,
                "nomor_antrean": item.nomor_antrean if item.nomor_antrean else f"A-{item.id}",
                "nama_pengguna": current_user.nama,
                "layanan": nama_layanan,
                "seksi": nama_seksi,
                "waktu_pendaftaran": waktu_format,
                "created_at": created_at_str,
                "nama_petugas": nama_petugas_riwayat, 
                "waktu_panggil": waktu_panggil_str,
                "waktu_selesai": waktu_selesai_str,
                "durasi_pelayanan": durasi_str,
                "status": item.status if item.status else "Menunggu"
            })
        return result
    except Exception as e:
        # Menampilkan error di terminal untuk tracking
        import traceback
        traceback.print_exc() 
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/api/admin/semua-riwayat")
def get_semua_riwayat_admin(
    db: Session = Depends(get_db),
    admin: models.Pegawai = Depends(get_current_admin)
):
    try:
        # Mengambil semua data antrean
        antrean_list = db.query(models.Antrean).order_by(models.Antrean.created_at.desc()).all()
        
        result = []
        for x in antrean_list:
            # Gunakan relasi ORM yang sudah didefinisikan di models.py
            nama_petugas = x.pegawai.nama if x.pegawai else "Belum Diproses"
            nama_user = x.pengguna.nama if x.pengguna else "Umum"
            nomor_induk_user = x.pengguna.nomor_induk if (x.pengguna and hasattr(x.pengguna, 'nomor_induk')) else "-"
            # Akses nama layanan melalui relasi
            nama_layanan = x.layanan.nama_layanan if x.layanan else "-"
            
            waktu_panggil_str = x.waktu_panggil.strftime("%H.%M") if x.waktu_panggil else "-"
            waktu_selesai_str = x.waktu_selesai.strftime("%H.%M") if x.waktu_selesai else "-"
            
            durasi_str = "-"
            if x.waktu_panggil and x.waktu_selesai:
                selisih = x.waktu_selesai - x.waktu_panggil
                durasi_menit = int(selisih.total_seconds() / 60)
                durasi_str = f"{durasi_menit} Menit"
            
            result.append({
                "id": x.id,
                "nomor_antrean": x.nomor_antrean or "-",
                "nomor_induk": nomor_induk_user,
                "nama_pengguna": nama_user,
                "layanan": x.layanan.nama_layanan if x.layanan else "-",# Ambil nama dari relasi
                "layanan_id": x.layanan_id,# Ambil ID
                "seksi": x.layanan.seksi if x.layanan else "-",
                "nama_petugas": nama_petugas, 
                "created_at": str(x.created_at) if x.created_at else "-",
                "waktu_panggil": waktu_panggil_str,
                "waktu_selesai": waktu_selesai_str,
                "durasi_pelayanan": durasi_str,
                "status": x.status or "Menunggu"
            })
            
        return result
    except Exception as e:
        print(f"Error pada get_semua_riwayat_admin: {e}") # Cek terminal untuk detailnya
        raise HTTPException(status_code=500, detail=str(e))
    
@app.put("/antrean/selesai/{nomor_antrean}")
async def proses_selesai_antrean_mobile(
    nomor_antrean: str, 
    data: SelesaiMobileRequest, 
    db: Session = Depends(get_db)
):
    antrean = db.query(models.Antrean).filter(
        models.Antrean.nomor_antrean == nomor_antrean
    ).first()
    
    if not antrean:
        raise HTTPException(status_code=404, detail=f"Nomor antrean {nomor_antrean} tidak ditemukan")

    try:
        antrean.status = "Selesai"
        antrean.waktu_selesai = datetime.now()
        if hasattr(antrean, 'estimasi'):
            antrean.estimasi = data.estimasi_akhir
            
        db.commit()
        return {"status": "success", "message": f"Antrean {nomor_antrean} berhasil diselesaikan."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

# @app.post("/admin/register-petugas", operation_id="register_petugas_admin")
@app.post("/admin/register-petugas")
def register_petugas(
    user: PetugasCreate, # Pastikan UserCreate sudah memiliki field layanan_id
    db: Session = Depends(get_db),
    admin: models.Pegawai = Depends(get_current_admin)
):
    # 1. Cek apakah email sudah ada di tabel Pegawai (karena ini registrasi petugas)
    existing_petugas = db.query(models.Pegawai).filter(models.Pegawai.email == user.email).first()
    if existing_petugas:
        raise HTTPException(status_code=400, detail="Email petugas sudah terdaftar")

    # 2. Validasi layanan_id (pastikan tidak null)
    if not user.layanan_id:
        raise HTTPException(status_code=400, detail="Layanan harus dipilih")

    # 3. Buat objek petugas baru
    new_petugas = models.Pegawai(
    nama=user.nama,
    email=user.email,
    password=hash_password(user.password),
    role="petugas",
    layanan_id=user.layanan_id
    # JANGAN PERNAH MENULIS: id=...,
)
    
    try:
        db.add(new_petugas)
        db.commit()
        db.refresh(new_petugas)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Gagal menyimpan ke database: {str(e)}")

    return {"message": "Petugas berhasil didaftarkan", "id": new_petugas.id}

# Pastikan Anda menggunakan dependensi Auth yang benar (misal: get_current_user)
@app.get("/antrean/check-active-ticket")
def check_active_ticket(db: Session = Depends(get_db), current_user: models.Pengguna = Depends(get_current_user)):
    try:
        # Gunakan current_user yang sudah diautentikasi, bukan token string
        jakarta_tz = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini = datetime.now(jakarta_tz).date()

        # Query mencari antrean aktif user tersebut
        antrean_aktif = db.query(models.Antrean).join(models.Layanan).filter(
            models.Antrean.pengguna_id == current_user.id,
            models.Antrean.status.notin_(["Selesai", "Batal"]),
            func.date(models.Antrean.created_at) == tanggal_hari_ini
        ).order_by(models.Antrean.id.desc()).first()

        if not antrean_aktif:
            return {"has_active_ticket": False}

        # Hitung jumlah di depan
        jumlah_di_depan = db.query(models.Antrean).join(models.Layanan).filter(
            models.Layanan.seksi == antrean_aktif.layanan.seksi,
            models.Antrean.status == "Menunggu",
            models.Antrean.id < antrean_aktif.id,
            func.date(models.Antrean.created_at) == tanggal_hari_ini
        ).count()

        status_raw = antrean_aktif.status.strip() if antrean_aktif.status else "Menunggu"
        status_clean = "Diproses" if status_raw in ["Sedang di Proses", "Diproses", "Dipanggil"] else "Menunggu"

        return {
            "has_active_ticket": True,
            "ticket_title": getattr(antrean_aktif.layanan, 'nama_layanan', "Layanan"),
            "nomor_antrean": antrean_aktif.nomor_antrean,
            "status_antrean": status_clean,
            "jumlah_di_depan": jumlah_di_depan,
            "seksi": antrean_aktif.layanan.seksi,
        }

    except Exception as e:
        print(f"Error check_active_ticket: {e}") 
        return {"has_active_ticket": False}
    
@app.get("/antrean/status/{nomor_antrean}")
def get_status_antrean_by_nomor(nomor_antrean: str, db: Session = Depends(get_db)):
    try:
        jakarta_tz = pytz.timezone("Asia/Jakarta")
        tanggal_hari_ini = datetime.now(jakarta_tz).date()

        # 1. Ambil Data Antrean
        antrean = db.query(models.Antrean)\
            .join(models.Layanan)\
            .filter(
                models.Antrean.nomor_antrean.ilike(nomor_antrean.strip()),
                func.date(models.Antrean.created_at) == tanggal_hari_ini
            ).first()

        if not antrean:
            raise HTTPException(status_code=404, detail="Antrean tidak ditemukan")

        seksi_terkait = antrean.layanan.seksi
        status_raw = antrean.status.strip().lower() if antrean.status else "menunggu"
        
        # 2. Tentukan Status Bersih
        status_clean = "Menunggu"
        if status_raw in ["sedang di proses", "diproses", "dipanggil", "sedang diproses"]:
            status_clean = "Diproses"
        elif status_raw == "selesai": status_clean = "Selesai"
        elif status_raw == "batal": status_clean = "Batal"

        # 3. Hitung Jumlah di Depan
        jumlah_di_depan = db.query(models.Antrean)\
                .join(models.Layanan)\
                .filter(
                    models.Layanan.seksi == seksi_terkait,
                    # Filter ketat: hanya hitung yang masih menunggu atau sedang diproses
                    models.Antrean.status.notin_(['selesai', 'batal', 'Selesai', 'Batal']),
                    models.Antrean.id < antrean.id,
                    func.date(models.Antrean.created_at) == tanggal_hari_ini
                ).count()

        # 4. Ambil Durasi Dinamis dari Meta Data (Mengikuti logika /predict)
        # Pastikan variabel le_uraian dan meta_data sudah di-import di file ini
        kategori_bersih = kelompokkan_uraian(antrean.layanan.nama_layanan)
        kategori_encoded = le_uraian.transform([kategori_bersih])[0] if kategori_bersih in le_uraian.classes_ else 0
        
        dict_rata_kategori = meta_data.get('dict_rata_kategori', {})
        # Ambil nilai dari model/metadata, default ke 4.0 jika tidak ditemukan
        durasi_per_orang = float(dict_rata_kategori.get(kategori_encoded, 4.0))
        
        return {
            "status": "success",
            "nomor_antrean": antrean.nomor_antrean,
            "status_antrean": status_clean,
            "jumlah_di_depan": jumlah_di_depan,
            "durasi_per_orang": round(durasi_per_orang, 2)
        }

    except Exception as e:
        print(f"Error status endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
    
# 1. Definisi Mapping (Letakkan di luar fungsi, di bagian atas file)
# SEKSI_MAPPING = {
#     11: {"nama": "Manajemen Akun & SSO", "kelompok": "Seksi 1"},
#     12: {"nama": "Update & Verifikasi Data", "kelompok": "Seksi 1"},
#     21: {"nama": "Website & Domain", "kelompok": "Seksi 2"},
#     22: {"nama": "Server & Hosting", "kelompok": "Seksi 2"}
# }

@app.get("/api/admin/daftar-petugas")
def get_daftar_petugas(db: Session = Depends(get_db), admin: models.Pegawai = Depends(get_current_admin)):
    # 1. Menggunakan joinedload agar relasi layanan langsung ikut terbawa (mengurangi query ke DB)
    petugas_list = db.query(models.Pegawai)\
                     .options(joinedload(models.Pegawai.layanan))\
                     .filter(models.Pegawai.role == "petugas")\
                     .all()
    
    output = []
    for p in petugas_list:
        # 2. Akses relasi langsung dari objek p (pastikan di model Pegawai ada relationship ke Layanan)
        nama_layanan = p.layanan.nama_layanan if p.layanan else "Belum Ditetapkan"
        
        # 3. Handle seksi_id dengan aman
        # info_seksi = SEKSI_MAPPING.get(p.seksi_id, {"nama": "Belum Ditetapkan", "kelompok": "-"})
        
        output.append({
            "id": p.id,
            "nama": p.nama,
            "email": p.email,
            "layanan_id": p.layanan_id, # Kirim juga ID-nya untuk debugging
            # "seksi_id": p.seksi_id,
            "nama_layanan": nama_layanan,
            # "nama_seksi": info_seksi["nama"],
            # "kelompok_seksi": info_seksi["kelompok"]
        })
    
    return output

@app.patch("/api/admin/user/{user_id}")
def update_petugas(user_id: int, request: dict, db: Session = Depends(get_db)):
    # Karena ini halaman Manajemen Petugas, kita hanya mencari di tabel Pegawai
    user = db.query(models.Pegawai).filter(models.Pegawai.id == user_id).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="Petugas tidak ditemukan")
    
    # Update field yang dikirim dari frontend
    if "nama" in request:
        user.nama = request["nama"]
    if "email" in request:
        user.email = request["email"]
    if "layanan_id" in request:
        user.layanan_id = request["layanan_id"]
    
    db.commit()
    db.refresh(user)
    
    return {"message": "Data petugas berhasil diperbarui"}

# @app.get("/api/admin/seksi-list")
# def get_seksi_list(admin: models.Pegawai = Depends(get_current_admin)):
#     # Mengembalikan format yang lebih informatif untuk dropdown
#     return [{"id": k, "label": f"{v['kelompok']}: {v['nama']}"} for k, v in SEKSI_MAPPING.items()]

# @app.delete("/api/admin/pengguna/{pengguna_id}")
# def delete_user(pengguna_id: int, db: Session = Depends(get_db), admin: models.Pegawai = Depends(get_current_admin)):
#     user = db.query(models.Pegawai).filter(models.Pegawai.role == "petugas", models.Pegawai.id == pengguna_id).first()
#     if not user:
#         raise HTTPException(status_code=404, detail="Petugas tidak ditemukan")
#     db.delete(user)
#     db.commit()
#     return {"message": "Petugas berhasil dihapus"}

@app.patch("/api/admin/pengguna/{pengguna_id}", operation_id="update_user_general")
def update_user(pengguna_id: int, user_data: UserUpdate, admin: models.Pegawai = Depends(get_current_admin), db: Session = Depends(get_db)):
    # Cari user berdasarkan ID saja, tanpa filter role yang ketat
    user = db.query(models.Pegawai).filter(models.Pegawai.id == pengguna_id).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="User tidak ditemukan")

    # Update field
    if user_data.nama:
        user.nama = user_data.nama
    if user_data.email:
        user.email = user_data.email
    # Tambahkan update untuk role jika perlu
    if user_data.role:
        user.role = user_data.role
    if user_data.password:
        user.password = hash_password(user_data.password)

    try:
        db.commit()
        db.refresh(user)
        return {"message": "Data berhasil diperbarui", "pengguna_id": user.id}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Gagal memperbarui data: {str(e)}")
    
@app.get("/api/admin/pengguna")
def get_all_users(db: Session = Depends(get_db), admin: models.Pegawai = Depends(get_current_admin)):
    try:
        # HANYA ambil dari tabel Pengguna.
        # Jika Anda ingin memfilter agar Admin tidak muncul di sini, ini sudah benar.
        pengguna_list = db.query(models.Pengguna).all()
        
        return [
            {
                "id": p.id,
                "nama": p.nama,
                "email": p.email,
                "role": p.role,
                "nomor_induk": p.nomor_induk,
                "is_active": p.is_active
            } for p in pengguna_list
        ]
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal mengambil data: {str(e)}")
    
@app.put("/admin/reset-password/{pengguna_id}")
def reset_password(
    pengguna_id: int, 
    request: ResetPasswordRequest, # Gunakan model di sini
    db: Session = Depends(get_db),
    admin: models.Pegawai = Depends(get_current_admin)
):
    user = db.query(models.Pegawai).filter(models.Pegawai.id == pengguna_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")
    
    # Ambil password dari model request
    user.password = hash_password(request.new_password)
    db.commit()
    
    return {"status": "success", "message": "Password berhasil direset"}

def authenticate_user(email, password, db):
    # 1. Cari di tabel Pegawai dulu
    user = db.query(models.Pegawai).filter(models.Pegawai.email == email).first()
    
    # 2. Jika tidak ada, baru cari di tabel Pengguna (Mahasiswa/Dosen)
    if not user:
        user = db.query(models.Pengguna).filter(models.Pengguna.email == email).first()
        
    if user and verify_password(password, user.password):
        return user
    return None