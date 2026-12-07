### FINAL : SUSUNAN PROGRAM UNTUK DIKEMBANGKAN LEBIH LANJUT

import os  # untuk akses file dan folder
import sqlite3
from datetime import datetime

# database dan file laporan disimpan di folder yang sama dengan program ini
FOLDER = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(FOLDER, "warmindo_express.db")

# status hanya boleh maju satu langkah: menunggu -> diproses -> selesai
URUTAN_STATUS = {"menunggu": "diproses", "diproses": "selesai"}

password_penjual = "warmindo.pacil"  # contoh password penjual

def database_baru():
    # CREATE TABLE IF NOT EXISTS tidak mengubah tabel yang sudah ada,
    # jadi database lama harus diganti dengan yang baru.
    if not os.path.exists(DB_FILE):
        return False
    cek = sqlite3.connect(DB_FILE)
    kolom = [k[1] for k in cek.execute("PRAGMA table_info(detail_pesanan)")]
    cek.close()
    return kolom != [] and "menu_id" not in kolom


if database_baru():
    cadangan = os.path.join(FOLDER, f"warmindo_express{datetime.now():%Y%m%d_%H%M%S}.db")
    os.replace(DB_FILE, cadangan)
    print(f"Database lama dicadangkan ke {os.path.basename(cadangan)}, dibuat database baru.")


db = sqlite3.connect(DB_FILE)
db.row_factory = sqlite3.Row  # hasil query bisa dibaca per nama kolom

# nomor antrean mengulang tiap hari, jadi pesanan selalu dicari berdasarkan tanggal hari ini
HARI_INI = "date(waktu_pesan) = date('now', 'localtime')"


MENU_AWAL = [
    ("Indomie Goreng Ori", 8000, "indomie"),
    ("Indomie Goreng Aceh", 8000, "indomie"),
    ("Indomie Goreng Rendang", 8000, "indomie"),
    ("Indomie Goreng Cabe Hijau", 8000, "indomie"),
    ("Indomie Goreng Ayam Geprek", 8000, "indomie"),
    ("Indomie Kuah Kari Ayam", 8000, "indomie"),
    ("Indomie Kuah Soto Mie", 8000, "indomie"),
    ("Indomie Kuah Ayam Bawang", 8000, "indomie"),
    ("Indomie Goreng Jumbo Spesial", 13000, "indomie"),
    ("Indomie Goreng Jumbo Rendang", 13000, "indomie"),
    ("Ekstra Keju", 3000, "ekstra"),
    ("Ekstra Kornet", 5000, "ekstra"),
    ("Ekstra Telur", 4000, "ekstra"),
    ("Ekstra Polos", 0, "ekstra"),
]


# ---------- Database ----------
def siapkan_database():
    db.executescript("""
    CREATE TABLE IF NOT EXISTS menu (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama TEXT NOT NULL,
        harga INTEGER NOT NULL,
        jenis TEXT NOT NULL            -- 'indomie' atau 'ekstra'
    );
    CREATE TABLE IF NOT EXISTS pesanan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama_pemesan TEXT NOT NULL,
        nomor_antrean INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'menunggu',
        total INTEGER NOT NULL,
        waktu_pesan TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS detail_pesanan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pesanan_id INTEGER NOT NULL REFERENCES pesanan(id),
        menu_id INTEGER NOT NULL REFERENCES menu(id),
        jumlah INTEGER NOT NULL,
        harga_satuan INTEGER NOT NULL
    );
    """)
    if db.execute("SELECT COUNT(*) FROM menu").fetchone()[0] == 0:
        # isi menu hanya saat database masih kosong
        db.executemany("INSERT INTO menu (nama, harga, jenis) VALUES (?, ?, ?)", MENU_AWAL)
    db.commit()


def ambil_menu(jenis):
    # daftar menu satu jenis, urut sesuai id
    return db.execute(
        "SELECT * FROM menu WHERE jenis = ? ORDER BY id", (jenis,)).fetchall()


def ambil_item(menu_id):
    return db.execute("SELECT * FROM menu WHERE id = ?", (menu_id,)).fetchone()


def cari_pesanan(nomor):
    return db.execute(
        f"SELECT * FROM pesanan WHERE nomor_antrean = ? AND {HARI_INI}",
        (nomor,)).fetchone()


def ambil_detail(pesanan_id):
    return db.execute(
        """SELECT m.nama, d.jumlah
           FROM detail_pesanan d JOIN menu m ON m.id = d.menu_id
           WHERE d.pesanan_id = ?""", (pesanan_id,)).fetchall()


# ---------- Laporan penjualan harian (file txt) ----------
# Format laporan:
# LAPORAN PENJUALAN TANGGAL yyyy-mm-dd
# ----------------------------------------
# Antrean : nomor
# Nama    : nama
# Pesanan :
#   - makanan xjumlah
# Total   : Rptotal
def file_penjualan_harian(nomor, nama, daftar_sementara, total):
    sekarang = datetime.now()
    nama_file = os.path.join(FOLDER, f"laporan_penjualan_{sekarang:%Y-%m-%d}.txt")
    file_baru = not os.path.exists(nama_file)

    with open(nama_file, "a", encoding="utf-8") as f:
        if file_baru:  # judul hanya ditulis sekali, saat file baru dibuat
            f.write(f"LAPORAN PENJUALAN TANGGAL {sekarang:%Y-%m-%d}\n")
            f.write("-" * 40 + "\n")
        f.write(f"Antrean : {nomor}\n")
        f.write(f"Nama    : {nama}\n")
        f.write("Pesanan :\n")
        for menu_id, jumlah in daftar_sementara.items():
            f.write(f"  - {ambil_item(menu_id)['nama']} x{jumlah}\n")
        f.write(f"Total   : {harga_dalam_rupiah(total)}\n")
        f.write("-" * 40 + "\n")


# ---------- Fungsi bantu ----------
def harga_dalam_rupiah(angka):
    return f"Rp{angka:,}".replace(",", ".")


def tampilkan_daftar_makanan():
    print("\n=== DAFTAR MAKANAN ===")
    for nomor, item in enumerate(ambil_menu("indomie"), start=1):
        print(f"{nomor}. {item['nama']} - {harga_dalam_rupiah(item['harga'])}")


def tampilkan_daftar_ekstra():
    print("\n=== DAFTAR EKSTRA ===")
    for nomor, item in enumerate(ambil_menu("ekstra"), start=1):
        print(f"{nomor}. {item['nama']} - {harga_dalam_rupiah(item['harga'])}")


def hitung_total(daftar_sementara):
    total = 0
    for menu_id, jumlah in daftar_sementara.items():
        total += ambil_item(menu_id)["harga"] * jumlah
    return total


def tampilkan_daftar_sementara(daftar_sementara):
    for menu_id, jumlah in daftar_sementara.items():
        item = ambil_item(menu_id)
        print(f"{item['nama']} x{jumlah} = {harga_dalam_rupiah(item['harga'] * jumlah)}")
    print(f"Total: {harga_dalam_rupiah(hitung_total(daftar_sementara))}")


def tunggu_kembali():
    while input("\nKetik 0 untuk kembali: ") != "0":
        print("Ketik angka 0 untuk kembali.")


# ---------- Fitur pembeli ----------
# daftar_sementara = {id menu di database: jumlah}
# karena indomie dan ekstra ada di satu tabel, id-nya pasti beda
# (tidak perlu lagi trik id negatif untuk ekstra)
def buat_pesanan_baru(daftar_sementara):
    daftar_indomie = ambil_menu("indomie")
    daftar_ekstra = ambil_menu("ekstra")

    while True:
        tampilkan_daftar_makanan()
        pilihan = input("\nMasukkan nomor makanan yang ingin dipesan (0 = kembali): ")
        if pilihan == "0":
            return
        if not pilihan.isdigit() or not 1 <= int(pilihan) <= len(daftar_indomie):
            print("Nomor makanan tidak ada.")
            continue

        indomie = daftar_indomie[int(pilihan) - 1]  # nomor tampilan mulai dari 1
        try:
            jumlah = int(input(f"Jumlah {indomie['nama']} (0 = batal): "))
        except ValueError:
            print("Jumlah harus berupa angka.")
            continue

        if jumlah == 0:
            print("Dibatalkan.")
            continue
        if jumlah < 0:
            print("Jumlah harus lebih dari nol.")
            continue

        daftar_sementara[indomie["id"]] = daftar_sementara.get(indomie["id"], 0) + jumlah
        print(f"Ditambahkan: {indomie['nama']} x{jumlah}")

        # ekstra hanya dipilih sekali, jumlahnya mengikuti jumlah indomie
        # (kalau tidak mau ekstra, pilih "Ekstra Polos")
        tampilkan_daftar_ekstra()
        while True:
            pilihan_ekstra = input(f"\nPilih satu ekstra untuk {jumlah} porsi: ")
            if not pilihan_ekstra.isdigit() or not 1 <= int(pilihan_ekstra) <= len(daftar_ekstra):
                print("Nomor ekstra tidak ada.")
                continue

            ekstra = daftar_ekstra[int(pilihan_ekstra) - 1]
            daftar_sementara[ekstra["id"]] = daftar_sementara.get(ekstra["id"], 0) + jumlah
            print(f"Ditambahkan: {ekstra['nama']} x{jumlah}")
            break  # keluar setelah satu ekstra dipilih


def lihat_list_pesanan(daftar_sementara):
    print("\n=== LIST PESANAN ===")
    if not daftar_sementara:
        print("Belum ada makanan yang dipilih.")
    else:
        tampilkan_daftar_sementara(daftar_sementara)
    tunggu_kembali()


def lakukan_pemesanan(daftar_sementara):
    if not daftar_sementara:
        print("\nList pesanan masih kosong. Pilih makanan di pilihan 1.")
        tunggu_kembali()
        return

    print("\n=== KONFIRMASI PESANAN ===")
    tampilkan_daftar_sementara(daftar_sementara)

    while True:
        nama = input("\nNama pemesan (0 = kembali): ").strip()
        if nama == "0":
            return
        if nama != "":
            break
        print("Nama pemesan tidak boleh kosong.")

    # nomor = nomor terbesar hari ini + 1 (COALESCE: kalau belum ada pesanan, mulai dari 0)
    nomor = db.execute(
        f"SELECT COALESCE(MAX(nomor_antrean), 0) + 1 FROM pesanan WHERE {HARI_INI}"
    ).fetchone()[0]
    total = hitung_total(daftar_sementara)

    cur = db.execute(
        "INSERT INTO pesanan (nama_pemesan, nomor_antrean, total, waktu_pesan) "
        "VALUES (?, ?, ?, datetime('now', 'localtime'))",
        (nama, nomor, total))
    pesanan_id = cur.lastrowid  # id pesanan yang baru saja dibuat

    for menu_id, jumlah in daftar_sementara.items():
        db.execute(
            "INSERT INTO detail_pesanan (pesanan_id, menu_id, jumlah, harga_satuan) "
            "VALUES (?, ?, ?, ?)",
            (pesanan_id, menu_id, jumlah, ambil_item(menu_id)["harga"]))
    db.commit()  # tanpa commit, perubahan tidak tersimpan permanen
    file_penjualan_harian(nomor, nama, daftar_sementara, total)  # HARUS sebelum clear()
    daftar_sementara.clear()

    print("\nPesanan berhasil dibuat!")
    print(f"Nomor antrean kamu: {nomor}")
    print(f"Total: {harga_dalam_rupiah(total)} (bayar langsung di kantin)")
    tunggu_kembali()


def lihat_status_antrean():
    while True:
        nomor = input("\nNomor antrean kamu (0 = kembali): ")
        if nomor == "0":
            return
        if not nomor.isdigit():
            print("Nomor antrean harus berupa angka.")
            continue

        pesanan = cari_pesanan(int(nomor))
        if pesanan is None:
            print("Nomor antrean tidak ditemukan.")
        else:
            if pesanan["status"] == "selesai":
                print(f"Antrean {pesanan['nomor_antrean']} a.n. {pesanan['nama_pemesan']}: {pesanan['status']}.")
                print("Segera ambil pesanan dan lakukan pembayaran di kantin")
            else:
                print(f"Antrean {pesanan['nomor_antrean']} a.n. {pesanan['nama_pemesan']}: {pesanan['status']}")


def menu_pembeli(daftar_sementara):
    while True:
        print("\n=== MENU PEMBELI ===")
        print("1 = Tambah pesanan baru")
        print("2 = Lihat list pesanan")
        print("3 = Konfirmasi pemesanan")
        print("4 = Lihat status antrean")
        print("0 = Kembali")
        pilihan = input("Pilih: ")

        if pilihan == "1":
            buat_pesanan_baru(daftar_sementara)
        elif pilihan == "2":
            lihat_list_pesanan(daftar_sementara)
        elif pilihan == "3":
            lakukan_pemesanan(daftar_sementara)
        elif pilihan == "4":
            lihat_status_antrean()
        elif pilihan == "0":
            return
        else:
            print("Pilihan tidak valid.")


# ---------- Fitur penjual ----------
def minta_password():
    isi = input("Password penjual (0 = kembali): ")
    if isi == "0":
        return False
    if isi == password_penjual:
        return True
    print("Password salah.")
    return False


def tampilkan_pesanan_masuk():
    print("\n=== PESANAN MASUK HARI INI ===")
    baris_pesanan = db.execute(
        f"SELECT * FROM pesanan WHERE status != 'selesai' AND {HARI_INI} "
        "ORDER BY nomor_antrean").fetchall()
    if not baris_pesanan:
        print("Tidak ada pesanan yang sedang aktif.")
    for p in baris_pesanan:
        print(f"\nAntrean {p['nomor_antrean']} - {p['nama_pemesan']} [{p['status']}]")
        for d in ambil_detail(p["id"]):
            print(f"  {d['nama']} x{d['jumlah']}")
        print(f"  Total: {harga_dalam_rupiah(p['total'])}")


def lihat_pesanan_masuk():
    tampilkan_pesanan_masuk()
    tunggu_kembali()


def ubah_status_pesanan():
    while True:
        tampilkan_pesanan_masuk()
        nomor = input("\nNomor antrean yang ingin diubah statusnya (0 = kembali): ")
        if nomor == "0":
            return
        if not nomor.isdigit():
            print("Nomor antrean harus berupa angka.")
            continue

        pesanan = cari_pesanan(int(nomor))
        if pesanan is None:
            print("Nomor antrean tidak ditemukan.")
            continue
        if pesanan["status"] == "selesai":
            print("Pesanan ini sudah selesai.")
            continue

        status_lama = pesanan["status"]
        status_baru = URUTAN_STATUS[status_lama]
        db.execute("UPDATE pesanan SET status = ? WHERE id = ?",
                   (status_baru, pesanan["id"]))
        db.commit()
        print(f"Antrean {pesanan['nomor_antrean']}: {status_lama} -> {status_baru}")


def menu_penjual():
    while True:
        print("\n=== MENU PENJUAL ===")
        print("1 = Lihat pesanan masuk")
        print("2 = Ubah status pesanan")
        print("0 = Kembali")
        pilihan = input("Pilih: ")

        if pilihan == "1":
            lihat_pesanan_masuk()
        elif pilihan == "2":
            ubah_status_pesanan()
        elif pilihan == "0":
            return
        else:
            print("Pilihan tidak valid.")


# ---------- Program utama ----------
def main():
    daftar_sementara = {}  # belum disimpan ke database sampai pembeli konfirmasi pemesanan
    while True:
        print("\n=== WARMINDO EXPRESS ===")
        print("1 = Masuk sebagai pembeli")
        print("2 = Masuk sebagai penjual")
        print("0 = Selesai")
        pilihan = input("Pilih: ")

        if pilihan == "1":
            menu_pembeli(daftar_sementara)
        elif pilihan == "2":
            if minta_password():
                menu_penjual()
        elif pilihan == "0":
            print("Terima kasih telah menggunakan Warmindo Express!")
            break
        else:
            print("Pilihan tidak valid.")


if __name__ == "__main__":
    siapkan_database()
    main()
    db.close()
