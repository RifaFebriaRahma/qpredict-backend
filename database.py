# database.py
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

DATABASE_URL = "postgresql://postgres:12345@localhost:5432/db_qpredict"

# Tambahkan parameter pool_size dan max_overflow
engine = create_engine(
    DATABASE_URL,
    pool_size=10,          # Meningkatkan koneksi standby dari 5 ke 10
    max_overflow=20,       # Memberikan ruang tambahan jika antrean sangat ramai
    pool_timeout=30,       # Menunggu 30 detik sebelum menyerah
    pool_recycle=1800      # Menyegarkan koneksi setiap 30 menit
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()