from datetime import datetime, timedelta
from jose import jwt
import bcrypt

# Bagian atas file
SECRET_KEY = "RIFA_DTI_UNAND_2026" 
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440 # 24 jam dalam menit

def create_access_token(data: dict, expires_delta: int = None):
    to_encode = data.copy()
    if expires_delta:
        # Ubah angka (detik) menjadi objek timedelta terlebih dahulu
        expire = datetime.utcnow() + timedelta(seconds=expires_delta)
    else:
        # Gunakan durasi default (misal 15 menit) jika expires_delta tidak diisi
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def hash_password(password: str):
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode('utf-8')

def verify_password(plain_password, hashed_password):
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False