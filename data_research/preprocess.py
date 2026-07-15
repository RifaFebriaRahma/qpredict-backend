import pandas as pd
import datetime

# 1. Load data asli (Format Excel .xlsx)
file_name = 'Datareal_Logbook_DTI_UNAND.xlsx'
df = pd.read_excel(file_name)

# 2. Bersihkan: Ambil yang 'Support' saja
df = df[df['Jenis Kegiatan'] == 'Support'].copy()

# Hapus baris jika ada Waktu Mulai atau Waktu Selesai yang kosong
df = df.dropna(subset=['Waktu Mulai', 'Waktu Selesai'])

# 3. Konversi ke format waktu dan Hitung Durasi (Menit)
def hitung_menit(row):
    try:
        # Konversi string/object ke time object jika perlu
        start_val = row['Waktu Mulai']
        end_val = row['Waktu Selesai']
        
        if isinstance(start_val, str):
            start_time = datetime.datetime.strptime(start_val, '%H:%M:%S').time()
        else:
            start_time = start_val
            
        if isinstance(end_val, str):
            end_time = datetime.datetime.strptime(end_val, '%H:%M:%S').time()
        else:
            end_time = end_val

        start = datetime.datetime.combine(datetime.date.today(), start_time)
        end = datetime.datetime.combine(datetime.date.today(), end_time)
        
        diff = (end - start).total_seconds() / 60
        return diff if diff >= 0 else 0 # Cegah nilai negatif
    except:
        return 0

df['durasi_menit'] = df.apply(hitung_menit, axis=1)

# 4. Ambil Fitur Angka
df['Tanggal'] = pd.to_datetime(df['Tanggal'])
df['hari_angka'] = df['Tanggal'].dt.dayofweek # 0=Senin

def extract_hour(val):
    if isinstance(val, str):
        return int(val.split(':')[0])
    return val.hour

df['jam'] = df['Waktu Mulai'].apply(extract_hour)

# 5. Mapping Seksi ke Angka secara otomatis
seksi_list = df['Seksi'].unique().tolist()
seksi_map = {nama: i for i, nama in enumerate(seksi_list)}
df['seksi_encoded'] = df['Seksi'].map(seksi_map)

print("Daftar Mapping Seksi (Catat ini untuk di Flutter nanti):")
print(seksi_map)

# 6. Simpan hasil yang sudah jadi angka semua
data_final = df[['hari_angka', 'jam', 'seksi_encoded', 'durasi_menit']]
# Gunakan r sebelum string folder agar tidak ada SyntaxWarning
data_final.to_csv('data_siap_training.csv', index=False)

print(r"\nBerhasil! File 'data_siap_training.csv' telah dibuat di folder D:\train_qpredict.")