from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, func
from sqlalchemy.orm import relationship
from database import Base

class Pengguna(Base):
    __tablename__ = "pengguna_layanan"

    id = Column(Integer, primary_key=True, index=True)
    nama = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)
    nomor_induk = Column(String, nullable=True)
    photo = Column(String, nullable=True)
    role = Column(String, default="mahasiswa") 
    is_active = Column(Integer, default=1)
    created_at = Column(DateTime, default=func.now())

class Pegawai(Base):
    __tablename__ = "pegawai"

    id = Column(Integer, primary_key=True, index=True)
    nama = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)
    role = Column(String, nullable=False) # 'admin' atau 'petugas'
    layanan_id = Column(Integer, ForeignKey("layanan.id"), nullable=True)

    # Relasi
    layanan = relationship("Layanan", backref="pegawai_list")
    antrean_list = relationship("Antrean", back_populates="pegawai")

class Antrean(Base):
    __tablename__ = "antrean"

    id = Column(Integer, primary_key=True, index=True)
    nomor_antrean = Column(String, nullable=True)
    status = Column(String, default="Menunggu")
    seksi = Column(String, nullable=True)
    
    # Relasi ke Pengguna dan Pegawai
    pengguna_id = Column(Integer, ForeignKey("pengguna_layanan.id"), nullable=True)
    pegawai_id = Column(Integer, ForeignKey("pegawai.id"), nullable=True)
    layanan_id = Column(Integer, ForeignKey("layanan.id"))
    
    waktu_panggil = Column(DateTime, nullable=True)
    waktu_selesai = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.now())

    # Relasi ORM
    pengguna = relationship("Pengguna", backref="antrean_user")
    pegawai = relationship("Pegawai", back_populates="antrean_list")
    layanan = relationship("Layanan", backref="antrean_list")

class Layanan(Base):
    __tablename__ = "layanan"

    id = Column(Integer, primary_key=True, index=True)
    nama_layanan = Column(String(255), nullable=False)
    standar_waktu_maksimal = Column(Integer, nullable=False)
    seksi = Column(String(100), nullable=False)

class Otentikasi(Base):
    __tablename__ = "otentikasi"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String)
    otp_code = Column(String)
    expires_at = Column(DateTime)
    created_at = Column(DateTime, default=func.now())