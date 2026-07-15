from email.mime import message
import random
from fastapi import APIRouter, Depends, HTTPException, status, Form, UploadFile, File
from typing import Optional, Union
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from sqlalchemy import cast, String, func, select
from jose import jwt, JWTError
import os
import pytz
from typing import Optional, List
from pydantic import BaseModel
from datetime import date, datetime, timedelta, timezone
from fastapi.security import OAuth2PasswordRequestForm
from fastapi_mail import FastMail, MessageSchema # <--- Perlu ini
from sqlalchemy import func
from fastapi import BackgroundTasks
from models import Otentikasi, Pengguna
from config import conf
from models import Antrean, Layanan
# Import local modules
from database import get_db
from models import Pengguna, Antrean
import models
from schemas import PenggunaCreate, AntreanCreate, UserLogin
from auth_utils import SECRET_KEY, ALGORITHM, hash_password, verify_password, create_access_token
from fastapi import BackgroundTasks, HTTPException, Depends, APIRouter

router = APIRouter(
    tags=["auth"]
)

# TokenUrl harus mengarah ke endpoint login
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

# Timezone Jakarta untuk sinkronisasi waktu operasional DTI
jakarta_tz = pytz.timezone("Asia/Jakarta")

# Konfigurasi SMTP (Contoh Gmail)
# conf = ConnectionConfig(
#     MAIL_USERNAME="email_anda@gmail.com", # Email yang digunakan untuk ngirim
#     MAIL_PASSWORD="kode_16_karakter_app_password", 
#     MAIL_FROM="email_anda@gmail.com",
#     MAIL_PORT=587,
#     MAIL_SERVER="smtp.gmail.com",
#     MAIL_STARTTLS=True,
#     MAIL_SSL_TLS=False,
# )

# ================= UTILS =================
def decode_access_token(token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError as e:
        print(f"❌ JWT Decode Error: {e}") 
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, 
            detail="Token tidak valid atau sudah kadaluarsa"
        )

# ================= CURRENT USER =================
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    payload = decode_access_token(token) 
    pengguna_id = payload.get("pengguna_id")
    tipe_user = payload.get("tipe", "pengguna")

    if not pengguna_id:
        raise HTTPException(status_code=401, detail="Token tidak valid")
    
    if tipe_user == "pegawai":
        user = db.query(models.Pegawai).filter(models.Pegawai.id == pengguna_id).first()
    else:
        user = db.query(models.Pengguna).filter(models.Pengguna.id == pengguna_id).first()

    if not user:
        raise HTTPException(status_code=401, detail="User tidak ditemukan")
    return user

def check_operasional():
    # jakarta_tz = pytz.timezone("Asia/Jakarta")
    # now = datetime.now(jakarta_tz)
    # # Cek Hari (Senin-Jumat = 0-4) dan Jam (08.00 - 15.59)
    # if now.weekday() >= 5 or not (8 <= now.hour < 16):
    #     raise HTTPException(
    #         status_code=status.HTTP_403_FORBIDDEN, 
    #         detail="Loket antrean hanya buka Senin-Jumat, pukul 08.00 - 16.00 WIB."
    #     )
    pass

# ================= REGISTER =================
@router.post("/register")
def register(user: PenggunaCreate, db: Session = Depends(get_db)):
    # 1. Cek apakah email sudah ada
    db_user = db.query(Pengguna).filter(Pengguna.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email sudah terdaftar")

    # 2. Hash password
    # hashed_pwd = hash_password(user.password)
    
    # 3. Buat instance user baru
    new_user = Pengguna(
        nama=user.nama,
        email=user.email,
        password=hash_password(user.password),
        role=user.role.lower(),
        nomor_induk=user.nomor_induk  # Perbaikan: menggunakan 'user' bukan 'user_data'
    )

    # 4. Simpan ke database
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # 5. Buat token
    token = create_access_token({"pengguna_id": new_user.id})

    # 6. Return response
    return {
        "access_token": token,
        "token_type": "bearer",
        "nama": new_user.nama,
        "email": new_user.email,
        "role": new_user.role,
        "nomor_induk": new_user.nomor_induk # Tambahkan ini agar muncul di response
    }

@router.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # 1. Cek di tabel Pegawai
    user = db.query(models.Pegawai).filter(models.Pegawai.email == form_data.username).first()
    tipe_user = "pegawai"
    
    # 2. Jika tidak ditemukan, cek di tabel Pengguna
    if not user:
        user = db.query(models.Pengguna).filter(models.Pengguna.email == form_data.username).first()
        tipe_user = "pengguna"

    if not user or not verify_password(form_data.password, user.password):
        raise HTTPException(status_code=401, detail="Email atau password salah")

    # 3. Buat token
    token = create_access_token({"pengguna_id": user.id, "tipe": tipe_user})

    # 4. Ambil info layanan
    layanan_id = None
    seksi = None
    
    if tipe_user == "pegawai":
        # Gunakan atribut yang sesuai dengan model Anda
        # Jika Anda menggunakan relasi, mungkin user.layanan.id
        layanan_id = getattr(user, 'layanan_id', None)
        if layanan_id:
            layanan = db.query(models.Layanan).filter(models.Layanan.id == layanan_id).first()
            if layanan:
                seksi = layanan.seksi # Ini string seksi

    return {
        "access_token": token,
        "token_type": "bearer",
        "id": user.id,
        "nama": user.nama,     # <--- INI AKAN MENGIRIM "Febryska Sudirman"
        "username": user.nama, # Tambahkan ini sebagai backup jika frontend mengambil data.username
        "email": user.email,
        "role": getattr(user, 'role', 'umum'),
        "tipe": tipe_user,
        "seksi": seksi,
        "layanan_id": layanan_id
    }

# ================= PROFILE (UPDATED TO MULTIPART FORM) =================
@router.get("/profile")
def get_profile(current_user: Pengguna = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "nama": current_user.nama,
        "email": current_user.email,
        "photo": current_user.photo
    }

@router.put("/profile")
async def update_profile(
    nama: str = Form(...),                      # 👈 Membaca data form-data dari Flutter
    email: str = Form(...),                         # 👈 Membaca data form-data dari Flutter
    password: Optional[str] = Form(None),           # 👈 Kolom password bersifat opsional
    avatar: Optional[UploadFile] = File(None),      # 👈 File foto profil bersifat opsional
    db: Session = Depends(get_db), 
    current_user: Union[models.Pengguna, models.Pegawai] = Depends(get_current_user)
):
    try:
        # 1. Validasi jika nama diubah, pastikan belum dipakai orang lain
        if nama != current_user.nama:
            existing_user = db.query(Pengguna).filter(Pengguna.nama == nama).first()
            if existing_user:
                raise HTTPException(status_code=400, detail="Nama sudah digunakan")
                
        # 2. Update data teks dasar
        current_user.nama = nama
        current_user.email = email
        
        # 3. Update password jika user mengetikkan password baru di Flutter
        if password:
            current_user.password = hash_password(password)

        # 4. Handle proses upload file gambar (Avatar) jika ada
        if avatar:
            # Ambil ekstensi asli berkas (misal: .png / .jpg)
            file_extension = os.path.splitext(avatar.filename)[1]
            # Buat nama file unik berdasarkan ID pengguna agar tidak bertabrakan
            filename = f"avatar_{current_user.id}{file_extension}"
            
            # Tentukan path direktori penyimpanan di backend
            static_dir = os.path.join("static", "avatars")
            os.makedirs(static_dir, exist_ok=True) # Memastikan folder static/avatars benar-benar ada
            
            filepath = os.path.join(static_dir, filename)

            # Baca file binary gambar dan tulis secara lokal ke folder server
            contents = await avatar.read()
            with open(filepath, "wb") as f:
                f.write(contents)

            # Update path URL foto ke dalam database PostgreSQL
            # Menggunakan IP 10.0.2.2 agar bisa diakses secara aman oleh emulator Android Anda
            # current_user.photo = f"http://10.0.2.2:8000/static/avatars/{filename}"
            # current_user.photo = f"http://10.121.210.204:8000/static/avatars/{filename}"
            current_user.photo = f"http://192.168.10.10:8000/static/avatars/{filename}"
            # current_user.photo = f"http://192.168.100.13:8000/static/avatars/{filename}"

        # 5. Commit perubahan ke database PostgreSQL
        db.add(current_user) 
        db.commit()
        db.refresh(current_user)
        
        return {
            "status": "success", 
            "message": "Profil berhasil diperbarui",
            "user": {
                "nama": current_user.nama,
                "email": current_user.email,
                "photo": current_user.photo # Mengembalikan URL foto terbaru ke aplikasi mobile
            }
        }
    except HTTPException as http_err:
        raise http_err
    except Exception as e:
        db.rollback()
        print(f"❌ UPDATE ERROR: {e}")
        raise HTTPException(status_code=500, detail=f"Gagal menyimpan perubahan: {str(e)}")

@router.post("/ambil-antrean")
def ambil_antrean(
    payload: AntreanCreate, 
    db: Session = Depends(get_db),
    current_user: Pengguna = Depends(get_current_user)  
):
    check_operasional()
    try:
        # 1. Ambil objek layanan
        layanan_db = db.query(Layanan).filter(Layanan.id == payload.layanan_id).first()
        if not layanan_db:
            raise HTTPException(status_code=404, detail="Layanan tidak ditemukan")

        # 2. Tentukan Prefix berdasarkan ID Layanan
        prefix_mapping = {1: "A1", 2: "A2", 3: "B1", 4: "B2"}
        prefix_final = prefix_mapping.get(layanan_db.id, "A1")

        # 3. Hitung jumlah antrean HANYA untuk layanan ini
        waktu_sekarang = datetime.now(jakarta_tz)
        total_count = db.query(Antrean).filter(
            Antrean.layanan_id == layanan_db.id, 
            func.date(Antrean.created_at) == date.today()
        ).count()

        # Generate nomor
        nomor_final_otomatis = f"{prefix_final}-{total_count + 1:03d}"

        # 4. Simpan ke Database
        new_antrean = Antrean(
            nomor_antrean=nomor_final_otomatis, 
            seksi=str(layanan_db.seksi), 
            layanan_id=layanan_db.id,
            status="Menunggu",
            pengguna_id=current_user.id,
            created_at=waktu_sekarang 
        )
        
        db.add(new_antrean)
        db.commit()
        db.refresh(new_antrean)
        
        return {"status": "success", "nomor_antrean": nomor_final_otomatis}
        
    except Exception as e:
        db.rollback()
        print(f"Error saat ambil antrean: {str(e)}") 
        raise HTTPException(status_code=500, detail=str(e))

# ================= CANCEL ANTREAN =================
@router.delete("/antrean/batal/{nomor_antrean}")
def batalkan_antrean(nomor_antrean: str, db: Session = Depends(get_db)):
    # Cari antrean yang statusnya 'Menunggu'
    antrean = db.query(Antrean).filter(
        Antrean.nomor_antrean == nomor_antrean,
        Antrean.status == "Menunggu"
    ).first()
    
    if not antrean:
        raise HTTPException(status_code=404, detail="Data antrean aktif tidak ditemukan")
    
    # Update status ke 'Batal'
    antrean.status = 'Batal'
    
    # HAPUS BARIS INI agar waktu_selesai tetap NULL
    # antrean.waktu_selesai = datetime.now() 
    
    db.commit()
    db.refresh(antrean)
    
    return {"status": "success", "message": f"Antrean {nomor_antrean} berhasil dibatalkan"}

@router.put("/antrean/{antrean_id}/panggil")
def panggil_antrean(antrean_id: int, petugas_id: int, petugas_layanan_id: int, db: Session = Depends(get_db)):
    # 1. Cari antrean
    antrean = db.query(Antrean).filter(Antrean.id == antrean_id).first()
    
    if not antrean:
        raise HTTPException(status_code=404, detail="Antrean tidak ditemukan")
        
    # 2. VALIDASI KEAMANAN: Pastikan layanan_id antrean cocok dengan layanan_id petugas
    if antrean.layanan_id != petugas_layanan_id:
        raise HTTPException(status_code=403, detail="Anda tidak berhak memanggil antrean layanan ini!")

    if antrean.status != "Menunggu":
        raise HTTPException(status_code=400, detail="Antrean sudah tidak dalam status Menunggu")

    antrean.status = "Diproses"
    antrean.petugas_id = petugas_id
    antrean.waktu_panggil = datetime.now(jakarta_tz)
    
    db.commit()
    return {"message": "Antrean berhasil dipanggil"}

# ================= DASHBOARD ANTREAN =================
@router.get("/antrean/dashboard")
def get_antrean_dashboard(db: Session = Depends(get_db)):
    try:
        antrean_aktif = db.query(Antrean).filter(
            Antrean.status.in_(["Menunggu", "Dipanggil", "Sedang Dilayani"])
        ).order_by(Antrean.created_at.asc()).all()
        
        hasil = []
        for item in antrean_aktif:
            nama_user = item.user.username if hasattr(item, 'user') and item.user else "Umum"
            
            hasil.append({
                "id": item.id,
                "nomor_antrean": item.nomor_antrean,
                "nama_pengguna": nama_user,
                "layanan": item.layanan,
                "waktu_pendaftaran": item.created_at.strftime("%H.%M") if item.created_at else "-",
                "estimasi": item.estimasi if item.estimasi is not None else 10,
                "status": item.status
            })
        return hasil
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Tambahkan ini di auth_routes.py
def get_current_admin(current_user: Pengguna = Depends(get_current_user)):
    # Asumsi: field 'role' ada di model Pengguna
    if getattr(current_user, 'role', None) != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Akses ditolak: Hanya Admin yang dapat melakukan ini"
        )
    return current_user

# ================= PASSWORD MANAGEMENT =================
class ForgotPasswordRequest(BaseModel):
    email: str

@router.post("/forgot-password")
async def forgot_password(request: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(Pengguna).filter(Pengguna.email == request.email).first()
    
    if not user:
        return {"message": "Jika email terdaftar, link reset telah dikirim."}

    reset_token = create_access_token({"pengguna_id": user.id}, expires_delta=600)
    # reset_link = f"http://10.0.2.2:8000/reset-password?token={reset_token}"
    reset_link = f"http://192.168.10.10/reset-password?token={reset_token}"
    # reset_link = f"http://192.168.100.13/reset-password?token={reset_token}"
    
    # 1. Definisikan MessageSchema terlebih dahulu
    message = MessageSchema(
        subject="Reset Password Aplikasi Q-Predict",
        recipients=[request.email],
        body=f"Halo, klik link berikut untuk mereset password: {reset_link}",
        subtype="plain"
    )
    
    # 2. Definisikan FastMail di sini (sebelum try)
    fm = FastMail(conf)

    # 3. Baru gunakan di dalam try
    try:
        await fm.send_message(message)
        print("INFO: Email berhasil dikirim")
    except Exception as e:
        print(f"ERROR LENGKAP: {e}")
        print("INFO: Email gagal terkirim, menggunakan mode fallback.")

    print(f"DEBUG: Link reset password: {reset_link}")

    return {
        "message": "Link reset password telah diproses.",
        "token": reset_token
    }

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

@router.post("/reset-password")
def reset_password(request: ResetPasswordRequest, db: Session = Depends(get_db)):
    payload = decode_access_token(request.token)
    pengguna_id = payload.get("pengguna_id")

    user = db.query(Pengguna).filter(Pengguna.id == pengguna_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")

    user.password = hash_password(request.new_password)
    db.commit()

    return {"message": "Password berhasil diperbarui"}

class OTPVerifyRequest(BaseModel):
    email: str
    otp: str

@router.post("/verify-otp")
def verify_otp(request: OTPVerifyRequest, db: Session = Depends(get_db)):
    otp_record = db.query(Otentikasi).filter(
        func.lower(Otentikasi.email) == request.email.lower()
    ).first()
    
    # 1. Cek apakah record ada
    if not otp_record:
        raise HTTPException(status_code=400, detail="OTP tidak ditemukan")
    
    # 2. Cek waktu kadaluarsa
    if datetime.utcnow() > otp_record.expires_at:
        db.delete(otp_record)
        db.commit()
        raise HTTPException(status_code=400, detail="Kode OTP sudah kadaluarsa")
    
    # 3. Cek apakah kode benar
    if otp_record.otp_code != request.otp:
        raise HTTPException(status_code=400, detail="Kode OTP salah")
    
    # 4. Jika berhasil, buat token dan hapus OTP
    user = db.query(Pengguna).filter(Pengguna.email == request.email).first()
    reset_token = create_access_token({"pengguna_id": user.id}, expires_delta=600)
    
    db.delete(otp_record)
    db.commit()
    
    return {"message": "Kode verifikasi valid", "reset_token": reset_token}

@router.post("/send-otp")
async def send_otp(
    request: ForgotPasswordRequest, 
    background_tasks: BackgroundTasks, 
    db: Session = Depends(get_db)
):
    # 1. Cek User
    user = db.query(Pengguna).filter(Pengguna.email == request.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Email tidak terdaftar")

    # 2. Logic OTP
    otp = str(random.randint(100000, 999999))
    expire = datetime.utcnow() + timedelta(minutes=5)
    
    otp_record = db.query(Otentikasi).filter(Otentikasi.email == request.email).first()
    if otp_record:
        otp_record.otp_code = otp
        otp_record.expires_at = expire
    else:
        new_otp = Otentikasi(email=request.email, otp_code=otp, expires_at=expire)
        db.add(new_otp)
    db.commit()
    
    # 3. PANGGIL BACKGROUND TASK DI DALAM FUNGSI INI (Bukan di global scope)
    background_tasks.add_task(send_email_task, request.email, otp)
    
    return {"message": "OTP terkirim"}

# Fungsi terpisah untuk pengiriman email
def send_email_task(email: str, otp: str):
    message = MessageSchema(
        subject="Kode OTP Reset Password",
        recipients=[email],
        body=f"Kode OTP Anda adalah {otp}. Berlaku selama 5 menit.",
        subtype="plain"
    )
    fm = FastMail(conf)

# Ubah fungsi pengiriman menjadi async
async def send_email_task(email: str, otp: str):
    message = MessageSchema(
        subject="Kode OTP Reset Password",
        recipients=[email],
        body=f"Kode OTP Anda adalah {otp}. Berlaku selama 5 menit.",
        subtype="plain"
    )
    fm = FastMail(conf)
    try:
        await fm.send_message(message)
    except Exception as e:
        print(f"DEBUG: Email Gagal: {e}")