# proyek-akhir-ddp1e-kel07
Kelompok 7 - Kode Asdos ZAYN
- Andinie Sophie Caprianti (2606806295)
- Rifqa Nailul Izzah (2606888446)
- Prima Juwita Hidarahayu (2606888300)

# Warmindo Express

Aplikasi web pemesanan makanan dan manajemen antrean digital untuk warung makan
Indomie (**Warmindo**), dibangun dengan **Python**, **Flask**, dan **SQLite**.

---

## 1. Deskripsi & Masalah yang Diangkat

Di warung makan Indomie (Warmindo) kantin pacil, pencatatan pesanan secara manua
(kertas/lisan) sering menimbulkan beberapa masalah operasional:

1. **Kesalahan Pencatatan Pesanan** — Pembeli memesan kombinasi varian Indomie
(goreng, kuah, jumbo), banyak topping/ekstra (keju, kornet, telur, atau polos),
serta catatan khusus (*pedas*, * telur setengah matang*, dll.) yang rawan salah
atau terlewat.
2. **Antrean Tidak Transparan** — Pembeli harus bolak-balik menanyakan status
pesanannya kepada penjual karena tidak ada papan antrean yang jelas.
3. **Pengelolaan Stok & Menu Kurang Terpantau** — Penjual kesulitan memperbarui
stok bahan atau harga menu secara cepat ketika ada item yang habis.
4. **Rekapitulasi Penjualan Manual** — Perhitungan omzet harian dan riwayat pesanan
sering baru direkap di akhir hari dan rawan selisih.

**Warmindo Express** menyelesaikan masalah tersebut dengan memisahkan antarmuka menjadi dua peran:
- **Pembeli**: memilih menu berdasarkan kategori (`semua`, `goreng`, `kuah`, `jumbo`), 
menambahkan ekstra dan catatan, mengelola list pesanan (keranjang), melakukan konfirmasi pemesanan 
untuk mendapatkan nomor antrean harian, serta memantau status pesanan (`menunggu` → `diproses` → `selesai`).
- **Penjual**: masuk melalui halaman login terproteksi untuk memantau pesanan masuk, mengubah status antrean, 
mengelola daftar menu/harga/stok, melihat ringkasan penjualan harian, serta menghasilkan laporan penjualan 
harian otomatis dalam format `.txt`.

> Proyek ini juga menyertakan [`final.py`](final.py) sebagai versi CLI awal sebelum 
> dikembangkan menjadi aplikasi web penuh di [`backend.py`](backend.py).

---

## 2. Library, Framework, dan Konsep Baru

| **Flask** (`Flask`, `render_template`, `request`, `session`, `redirect`, `url_for`, `flash`, `g`)
- Micro-framework web untuk routing HTTP (`@app.route`, `@app.post`), 
- manajemen sesi berbasis cookie, 
- notifikasi *flash message*, dan
- rendering HTML dinamis melalui **Jinja2**. 
| **Jinja2 Template Inheritance & Custom Filter** 
- Struktur layout terpusat di [`templates/base.html`](templates/base.html), 
- Custom filter `rupiah` (format `Rp8.000`) dan `foto` (pemeriksaan ketersediaan gambar menu).
| **SQLite (`sqlite3`) + WAL Mode**
- Database relasional ringan tanpa server terpisah dengan `PRAGMA journal_mode=WAL;` untuk mendukung akses baca-tulis bersamaan secara aman.
| **Transaksi Atomik (`BEGIN IMMEDIATE`)** 
- Mengunci transaksi database saat proses checkout agar pengecekan stok dan pengurangan stok tidak mengalami *race condition*.
| **Decorator Autentikasi (`functools.wraps`)** 
- Decorator `@wajib_login_penjual` untuk membatasi akses ke seluruh route khusus penjual.
| **Environment Variable (`os.environ`)** |
- Menyimpan konfigurasi sensitif (`PASSWORD_PENJUAL` dan `SECRET_KEY`) di luar kode sumber dengan nilai default untuk pengembangan lokal.

---

## 3. Integrasi ke Fungsi Inti & Penonjolan Kode Penting

### A. Skema Database & Koneksi Per-Request (`get_db` & `siapkan_database`)
Database terdiri dari 3 tabel relasional: `menu`, `pesanan`, dan `detail_pesanan`. Koneksi dikelola per-request menggunakan objek global `g` milik Flask dan otomatis ditutup saat konteks request berakhir (`@app.teardown_appcontext`). 
Selain itu, `database_baru()` dan `siapkan_database()` menangani migrasi skema lama secara aman.

```python
def get_db():
    # satu koneksi per request; disimpan di g supaya dipakai ulang selama request itu
    if "db" not in g:
        g.db = sqlite3.connect(DB_FILE, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL;")
    return g.db

@app.teardown_appcontext
def tutup_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()
```

### B. Pemisahan Peran Navigasi & Session Keranjang
- `@app.before_request` (`tentukan_peran`) mendeteksi endpoint yang sedang diakses (`HALAMAN_PEMBELI` vs `HALAMAN_PENJUAL`) untuk menyesuaikan menu navigasi.
- `@app.context_processor` (`data_umum`) menyuntikkan `jumlah_item`, `peran`, dan `penjual_masuk` ke seluruh template HTML.
- Keranjang belanja disimpan di `session["keranjang"]` sebelum checkout agar tidak membebani database untuk pesanan yang belum dikonfirmasi.

### C. Checkout Atomik & Penomoran Antrean Harian (`pesan`)
Saat pembeli menekan tombol pesan, fungsi `pesan()` menghitung total kebutuhan stok (Indomie + seluruh ekstra berbayar), mengunci database dengan `BEGIN IMMEDIATE`, memvalidasi stok, mengurangi stok, lalu membuat nomor antrean harian otomatis (`MAX(nomor_antrean) + 1` untuk tanggal hari ini):

```python
    try:
        db.execute("BEGIN IMMEDIATE")
        for mid, qty in kebutuhan_stok.items():
            row = db.execute("SELECT nama, stok FROM menu WHERE id = ?", (mid,)).fetchone()
            if row is None or row["stok"] < qty:
                db.rollback()
                ...
                return redirect(url_for("keranjang"))

        for mid, qty in kebutuhan_stok.items():
            db.execute("UPDATE menu SET stok = stok - ? WHERE id = ?", (qty, mid))

        nomor = db.execute(
            f"SELECT COALESCE(MAX(nomor_antrean), 0) + 1 FROM pesanan WHERE {HARI_INI}"
        ).fetchone()[0]
        ...
        db.commit()
    except sqlite3.Error:
        db.rollback()
```

### D. Proteksi Endpoint Penjual & Transisi Status Terkendali
Halaman penjual dilindungi decorator `@wajib_login_penjual`. Status pesanan hanya dapat bergerak maju satu arah sesuai `URUTAN_STATUS = {"menunggu": "diproses", "diproses": "selesai"}`. Ketika status berubah menjadi `selesai`, `file_penjualan_harian()` otomatis mencatat struk transaksi ke file `laporan_penjualan_YYYY-MM-DD.txt`.

```python
def wajib_login_penjual(fungsi):
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        if not session.get("penjual"):
            flash("Masuk dulu sebagai penjual.", "galat")
            return redirect(url_for("login_penjual"))
        return fungsi(*args, **kwargs)
    return pembungkus
```

---

## 4. Dependensi & `requirements.txt`

Aplikasi ini hanya membutuhkan **Flask** sebagai dependensi eksternal; seluruh modul lainnya (`sqlite3`, `os`, `datetime`, `functools`) merupakan bagian dari *Python Standard Library*.

Isi [`requirements.txt`](requirements.txt):
```text
Flask==3.1.3
```

---

## 5. Struktur Folder

```text
final/
├── backend.py               # Aplikasi web utama (Flask routes, logika bisnis, SQLite)
├── final.py                 # Versi CLI awal (untuk run di terminal)
├── requirements.txt         # Daftar dependensi Python
├── .gitignore               # Daftar file/folder yang diabaikan Git
├── README.md                # Dokumentasi proyek
├── warmindo_express.db      # File database SQLite (otomatis dibuat jika belum ada)
├── static/
│   └── style.css            # Stylesheet antarmuka web
└── templates/
    ├── base.html            # Template induk (header, navigasi peran, flash message)
    ├── index.html           # Halaman utama pemilihan peran (Pembeli / Penjual)
    ├── menu.html            # Daftar menu Indomie + filter kategori & stok
    ├── ekstra.html          # Pilihan topping ekstra (multi-select) & catatan pesanan
    ├── keranjang.html       # List pesanan, ubah jumlah, dan form checkout
    ├── status.html          # Papan antrean pembeli hari ini
    ├── login.html           # Halaman login penjual
    ├── penjual.html         # Dasbor penjual (pesanan aktif, selesai, omzet harian)
    └── kelola_menu.html     # Halaman tambah, ubah harga/stok, dan hapus menu
```

---

## 6. Konfigurasi `.gitignore`

File [`.gitignore`](.gitignore) disiapkan agar berkas hasil kompilasi lokal, virtual environment, database runtime, maupun file sensitif tidak ikut terunggah ke repositori Git:
- `__pycache__/`, `*.py[cod]`, `venv/`, `.venv/` — cache Python dan environment lokal.
- `*.db`, `*.db-wal`, `*.db-shm`, `warmindo_express_lama_*.db` — file database SQLite runtime dan cadangan migrasi.
- `laporan_penjualan_*.txt` — output laporan penjualan harian yang dihasilkan saat runtime.
- `.env`, `.DS_Store` — variabel rahasia lokal dan metadata sistem operasi.

---

## 7. Keterbacaan Kode

Beberapa praktik yang diterapkan pada kode sumber untuk menjaga keterbacaan dan kemudahan pemeliharaan:
**Penamaan Konsisten & Deskriptif**: 
- Variabel, fungsi, dan nama tabel menggunakan bahasa Indonesia yang jelas sesuai domain masalah (`ambil_menu`, `isi_keranjang`, `ubah_jumlah_keranjang`, `wajib_login_penjual`).
**Pengelompokan Bagian (*Sectioning*)**:
- Fungsi pada [`backend.py`](backend.py) dikelompokkan dengan pemisah komentar (`# ---------- Database ----------`, `# ---------- Halaman pembeli ----------`, `# ---------- Halaman penjual ----------`).
**Fungsi Kecil & Terfokus**:
- Setiap fungsi memiliki satu tanggung jawab jelas (misalnya `jumlah_valid()`, `ambil_polos()`, `ambil_detail()`).
**Komentar Berfokus pada *Why***: 
- Komentar menjelaskan alasan desain di balik keputusan teknis (seperti alasan penggantian database lama pada `database_baru()` dan alasan penggunaan `g` di `get_db()`).
**Modularisasi Template**: 
- Seluruh halaman HTML mewarisi kerangka dari [`templates/base.html`](templates/base.html) sehingga tidak ada duplikasi struktur `<head>` maupun navigasi.

---

## 8. Instalasi & Cara Menjalankan

### Prasyarat
- **Python 3.10+** dan `pip` terpasang di sistem Anda.

### Langkah Instalasi

1. **Masuk ke direktori proyek**:
   ```bash
   cd /path/to/final
   ```

2. **(Opsional, disarankan) Buat dan aktifkan virtual environment**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # macOS / Linux
   # .venv\Scripts\activate    # Windows
   ```

3. **Instal dependensi**:
   ```bash
   pip install -r requirements.txt
   ```

### Menjalankan Aplikasi Web (Utama)

```bash
python3 backend.py
```

Setelah server berjalan, buka browser dan akses:
- `http://127.0.0.1:5000`

#### Kredensial & Konfigurasi Penjual
- **Password login penjual default**: `warmindo.pacil`
- Anda dapat mengubah password penjual dan secret key sesi melalui environment variable sebelum menjalankan aplikasi:
  ```bash
  export PASSWORD_PENJUAL="password-baru-anda"
  export SECRET_KEY="kunci-rahasia-flask-anda"
  python3 backend.py
  ```

### Menjalankan Versi CLI (Opsional)

Jika ingin mencoba versi antarmuka terminal awal:
```bash
python3 final.py
```
