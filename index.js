const express = require("express");
const { Pool } = require("pg");
const cors = require("cors");

const app = express();
app.use(cors());
app.use(express.json());

// KONFIGURASI SESUAI DATABASE_URL KAMU
const pool = new Pool({
  user: "postgres",
  host: "localhost",
  database: "db_qpredict", // Sudah disesuaikan
  password: "12345", // Sudah disesuaikan
  port: 5432,
});

// TEST KONEKSI (Opsional tapi berguna)
pool.connect((err, client, release) => {
  if (err) {
    return console.error("Gagal koneksi ke database:", err.stack);
  }
  console.log("Koneksi ke PostgreSQL Berhasil");
  release();
});

app.post("/api/login", async (req, res) => {
  // ... kode login kamu ...
});

// --- ROUTE RIWAYAT ANTRIAN ---
app.get("/api/antrian", async (req, res) => {
  try {
    // UBAH DARI 'antrian' MENJADI 'antrean'
    const result = await pool.query("SELECT * FROM antrean ORDER BY id DESC");
    res.json(result.rows);
  } catch (err) {
    console.error("Detail Error:", err.message);
    res.status(500).json({ error: err.message });
  }
});

app.get("/api/admin/users", async (req, res) => {
  try {
    // Sesuaikan dengan nama pool/db Anda (misal: db, client, atau pool)
    // Pastikan nama tabelnya sesuai dengan di pgAdmin yaitu 'users'
    const result = await db.query(
      "SELECT id, username, email, role FROM users ORDER BY id ASC",
    );

    // Kirim data hasil query ke frontend
    res.status(200).json(result.rows);
  } catch (error) {
    console.error("Error database:", error);
    res.status(500).json({ message: "Terjadi kesalahan pada server" });
  }
});

app.listen(3000, "0.0.0.0", () => {
  console.log("Backend berjalan di port 3000");
});
