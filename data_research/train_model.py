import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error
import joblib

# 1. Load data yang sudah bersih
df = pd.read_csv('data_siap_training.csv')

# 2. Pisahkan Fitur (X) dan Target (y)
# Fitur: hari, jam, seksi. Target: durasi_menit
X = df[['hari_angka', 'jam', 'seksi_encoded']]
y = df['durasi_menit']

# 3. Bagi data menjadi data Training dan data Testing (80% training, 20% testing)
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# 4. Inisialisasi dan Training Model Random Forest
# n_estimators=100 artinya kita menggunakan 100 pohon keputusan
model = RandomForestRegressor(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

# 5. Evaluasi Model
prediksi = model.predict(X_test)
error = mean_absolute_error(y_test, prediksi)

print(f"Model selesai dilatih!")
print(f"Rata-rata error prediksi: {error:.2f} menit")

# 6. SIMPAN MODEL
# File ini yang akan dipanggil oleh FastAPI nanti
joblib.dump(model, 'model_antrean_rf.pkl')
print("Model berhasil disimpan dengan nama: model_antrean_rf.pkl")