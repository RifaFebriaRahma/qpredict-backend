from database import SessionLocal
from models import User
from auth_utils import hash_password

db = SessionLocal()
user = db.query(User).filter(User.username == "admin_dti").first()

if user:
    # Hash password baru 'admin123'
    new_hash = hash_password("admin123")
    user.password = new_hash
    db.commit()
    print(f"✅ User {user.username} berhasil di-reset.")
    print(f"✅ New Hash: {new_hash}")
else:
    print("❌ User tidak ditemukan.")