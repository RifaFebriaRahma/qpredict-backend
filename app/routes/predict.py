from fastapi import APIRouter
from pydantic import BaseModel
from app.services.model_service import predict_waiting_time

router = APIRouter()

# Schema data yang dikirim dari Flutter
class PredictRequest(BaseModel):
    seksi_id: int  # 0 atau 1 sesuai mapping
    jumlah_antrean: int # Jumlah orang yang sedang menunggu di database

@router.post("/predict")
def predict(data: PredictRequest):
    # Kita panggil fungsi service yang sudah kita perbaiki tadi
    # Fungsi ini di dalamnya sudah otomatis mengambil Jam dan Hari real-time
    hasil = predict_waiting_time(
        seksi_id=data.seksi_id, 
        jumlah_antrean=data.jumlah_antrean
    )

    return {
        "status": "success",
        "estimasi_waktu_tunggu_menit": hasil,
        "satuan": "menit"
    }