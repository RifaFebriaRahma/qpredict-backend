from pydantic import BaseModel, EmailStr
from typing import Optional, Literal

# =====================================================
# PENGGUNA (Mahasiswa, Dosen, Tendik)
# =====================================================
class PenggunaCreate(BaseModel):
    nama: str
    email: EmailStr
    password: str
    nomor_induk: Optional[str] = None
    photo: Optional[str] = None
    role: Literal["mahasiswa", "dosen", "tendik"] = "mahasiswa"

class PenggunaUpdate(BaseModel):
    nama: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    nomor_induk: Optional[str] = None
    is_active: Optional[int] = None

class PenggunaResponse(BaseModel):
    id: int
    nama: str
    email: EmailStr
    nomor_induk: Optional[str] = None
    photo: Optional[str] = None
    role: str

    class Config:
        from_attributes = True

# =====================================================
# PEGAWAI (Admin & Petugas)
# =====================================================
class PegawaiResponse(BaseModel):
    id: int
    nama: str
    email: EmailStr
    role: str
    layanan_id: Optional[int] = None

    class Config:
        from_attributes = True

class PetugasCreate(BaseModel):
    nama: str
    email: EmailStr
    password: str
    role: str = "petugas"
    layanan_id: int

# =====================================================
# ANTREAN
# =====================================================
class AntreanCreate(BaseModel):
    layanan_id: int 
    status: Optional[str] = "Menunggu"

class AntreanResponse(BaseModel):
    id: int
    nomor_antrean: Optional[str]
    status: str
    layanan_id: int
    pengguna_id: Optional[int]
    pegawai_id: Optional[int]

    class Config:
        from_attributes = True

class PredictRequest(BaseModel):
    jam_mulai: str
    layanan: str
    seksi: str
    nama_staff: str
    prev_duration: float

# =====================================================
# OTENTIKASI & PROFIL
# =====================================================
class UserLogin(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class UpdateProfileSchema(BaseModel):
    nama: str
    email: EmailStr
    password: Optional[str] = None