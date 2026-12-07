import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (  # pyright: ignore[reportMissingImports]
    Flask, flash, g, redirect, render_template, request, session, url_for
)

FOLDER = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(FOLDER, "warmindo_express.db")
PASSWORD_PENJUAL = os.environ.get("PASSWORD_PENJUAL", "warmindo.pacil")

def database_baru():
    # CREATE TABLE IF NOT EXISTS tidak mengubah tabel yang sudah ada,
    # jadi database lama harus diganti dengan yang baru.
    if not os.path.exists(DB_FILE):
        return False
    cek = sqlite3.connect(DB_FILE)
    kolom = [k[1] for k in cek.execute("PRAGMA table_info(detail_pesanan)")]
    cek.close()
    return kolom != [] and ("menu_id" not in kolom or "ekstra_id" not in kolom)


if database_baru():
    cadangan = os.path.join(FOLDER, f"warmindo_express_lama_{datetime.now():%Y%m%d_%H%M%S}.db")
    os.replace(DB_FILE, cadangan)
    print(f"Database lama dicadangkan ke {os.path.basename(cadangan)}, dibuat database baru.")


# status hanya boleh maju satu langkah: menunggu -> diproses -> selesai
URUTAN_STATUS = {"menunggu": "diproses", "diproses": "selesai"}
LANGKAH_STATUS = ["menunggu", "diproses", "selesai"]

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
    ("Polos", 0, "ekstra"),
]

# foto bungkus per menu (file ada di static/img); menu tanpa foto tampil kotak kosong
FOTO_MENU = {
    "Indomie Goreng Ori": "mie-goreng.png",
    "Indomie Goreng Aceh": "mie-goreng-aceh.png",
    "Indomie Goreng Rendang": "mie-goreng-rendang.png",
    "Indomie Goreng Cabe Hijau": "mie-goreng-cabe-ijo.png",
    "Indomie Goreng Ayam Geprek": "ayam-geprek.png",
    "Indomie Kuah Kari Ayam": "kari-ayam.png",
    "Indomie Kuah Soto Mie": "soto-mie.png",
    "Indomie Kuah Ayam Bawang": "ayam-bawang.png",
    "Indomie Goreng Jumbo Spesial": "mie-goreng.png",
    "Indomie Goreng Jumbo Rendang": "mie-goreng-rendang.png",
}

# halaman yang menentukan peran (dipakai untuk menu navigasi)
HALAMAN_PEMBELI = {"menu", "pilih_ekstra", "tambah_keranjang", "keranjang",
                   "hapus_dari_keranjang", "pesan", "status"}
HALAMAN_PENJUAL = {"login_penjual", "keluar_penjual", "dasbor_penjual", "ubah_status"}

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "ganti-dengan-teks-rahasia-kamu")


# ---------- Database ----------
def get_db():
    # satu koneksi per request; disimpan di g supaya dipakai ulang selama request itu
    if "db" not in g:
        g.db = sqlite3.connect(DB_FILE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def tutup_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def siapkan_database():
    db = get_db()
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
        menu_id INTEGER NOT NULL REFERENCES menu(id),   -- indomie
        ekstra_id INTEGER NOT NULL REFERENCES menu(id), -- ekstra (submenu indomie)
        jumlah INTEGER NOT NULL,
        harga_satuan INTEGER NOT NULL
    );
    """)
    if db.execute("SELECT COUNT(*) FROM menu").fetchone()[0] == 0:
        db.executemany("INSERT INTO menu (nama, harga, jenis) VALUES (?, ?, ?)", MENU_AWAL)
    # database lama masih memakai nama "Ekstra Polos"
    db.execute("UPDATE menu SET nama = 'Polos' WHERE nama = 'Ekstra Polos'")
    db.commit()


def ambil_menu(jenis):
    return get_db().execute(
        "SELECT * FROM menu WHERE jenis = ? ORDER BY id", (jenis,)).fetchall()


def ambil_item(menu_id, jenis=None):
    # jenis diisi kalau kita mau memastikan item itu indomie / ekstra
    sql, param = "SELECT * FROM menu WHERE id = ?", [menu_id]
    if jenis:
        sql += " AND jenis = ?"
        param.append(jenis)
    return get_db().execute(sql, param).fetchone()


def cari_pesanan(nomor):
    return get_db().execute(
        f"SELECT * FROM pesanan WHERE nomor_antrean = ? AND {HARI_INI}",
        (nomor,)).fetchone()


def ambil_detail(pesanan_id):
    return get_db().execute(
        """SELECT m.nama, e.nama AS ekstra, d.jumlah
           FROM detail_pesanan d
           JOIN menu m ON m.id = d.menu_id
           JOIN menu e ON e.id = d.ekstra_id
           WHERE d.pesanan_id = ? ORDER BY d.id""", (pesanan_id,)).fetchall()


# ---------- Template bantuan ----------
@app.template_filter("rupiah")
def rupiah(angka):
    return f"Rp{angka:,}".replace(",", ".")


@app.template_filter("foto")
def foto(nama):
    berkas = FOTO_MENU.get(nama)
    return url_for("static", filename=f"img/{berkas}") if berkas else None


@app.before_request
def tentukan_peran():
    # peran menentukan isi menu navigasi: pembeli atau penjual
    if request.endpoint in HALAMAN_PEMBELI:
        session["peran"] = "pembeli"
    elif request.endpoint in HALAMAN_PENJUAL:
        session["peran"] = "penjual"


@app.context_processor
def data_umum():
    # jumlah_item = jumlah porsi indomie; ekstra hanya submenu, tidak dihitung
    jumlah_item = sum(baris["j"] for baris in ambil_keranjang())
    return {"jumlah_item": jumlah_item, "peran": session.get("peran"),
            "penjual_masuk": session.get("penjual", False)}


# ---------- Laporan penjualan harian (satu-satunya yang memakai file txt) ----------
# Format laporan:
# LAPORAN PENJUALAN TANGGAL yyyy-mm-dd
# ----------------------------------------
# Antrean : nomor
# Nama    : nama
# Pesanan :
#   - makanan xjumlah
# Total   : Rptotal
def file_penjualan_harian(nomor, nama, item, total):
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
        for i in item:
            f.write(f"  - {i['nama']} x{i['jumlah']}\n")
            f.write(f"      {i['ekstra']}\n")
        f.write(f"Total   : {rupiah(total)}\n")
        f.write("-" * 40 + "\n")


# ---------- Keranjang (disimpan di session, bukan di database) ----------
# session["keranjang"] = [{"i": id indomie, "e": id ekstra, "j": jumlah}, ...]
# satu baris = satu menu indomie beserta ekstranya (submenu), bukan dua menu terpisah
def ambil_keranjang():
    keranjang = session.get("keranjang", [])
    return keranjang if isinstance(keranjang, list) else []  # format lama diabaikan


def isi_keranjang():
    item, total = [], 0
    for urutan, baris in enumerate(ambil_keranjang()):
        indomie = ambil_item(baris["i"])
        ekstra = ambil_item(baris["e"])
        if indomie is None or ekstra is None:
            continue
        harga_satuan = indomie["harga"] + ekstra["harga"]
        subtotal = harga_satuan * baris["j"]
        item.append({"id": urutan, "nama": indomie["nama"], "ekstra": ekstra["nama"],
                     "indomie_id": indomie["id"], "ekstra_id": ekstra["id"],
                     "jumlah": baris["j"], "harga": harga_satuan, "subtotal": subtotal})
        total += subtotal
    return item, total


def jumlah_valid(teks):
    return teks.isdigit() and 1 <= int(teks) <= 99


# ---------- Halaman pembeli ----------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/menu")
def menu():
    # langkah 1: pilih varian indomie dan jumlahnya
    return render_template("menu.html", makanan=ambil_menu("indomie"))


@app.route("/ekstra/<int:indomie_id>")
def pilih_ekstra(indomie_id):
    # langkah 2: pilih ekstra (atau polos) untuk indomie yang tadi dipilih
    indomie = ambil_item(indomie_id, "indomie")
    jumlah = request.args.get("jumlah", "")
    if indomie is None:
        flash("Menu tidak ditemukan.", "galat")
        return redirect(url_for("menu"))
    if not jumlah_valid(jumlah):
        flash("Jumlah harus angka 1 sampai 99.", "galat")
        return redirect(url_for("menu"))
    return render_template("ekstra.html", indomie=indomie, jumlah=int(jumlah),
                           daftar_ekstra=ambil_menu("ekstra"))


@app.post("/keranjang/tambah")
def tambah_keranjang():
    indomie = ambil_item(request.form.get("indomie_id", "0"), "indomie") \
        if request.form.get("indomie_id", "").isdigit() else None
    jumlah_teks = request.form.get("jumlah", "")
    if indomie is None or not jumlah_valid(jumlah_teks):
        flash("Pesanan tidak valid. Pilih menu lagi.", "galat")
        return redirect(url_for("menu"))

    jumlah = int(jumlah_teks)

    # ekstra wajib dipilih tepat satu (kalau tidak mau, pilih "Ekstra Polos")
    id_ekstra = request.form.get("ekstra", "")
    ekstra = ambil_item(int(id_ekstra), "ekstra") if id_ekstra.isdigit() else None
    if ekstra is None:
        flash("Pilih satu ekstra dulu.", "galat")
        return redirect(url_for("pilih_ekstra", indomie_id=indomie["id"], jumlah=jumlah))

    keranjang = ambil_keranjang()
    # indomie yang sama dengan ekstra yang sama digabung jadi satu baris
    for baris in keranjang:
        if baris["i"] == indomie["id"] and baris["e"] == ekstra["id"]:
            baris["j"] = min(baris["j"] + jumlah, 99)
            break
    else:
        keranjang.append({"i": indomie["id"], "e": ekstra["id"], "j": jumlah})
    session["keranjang"] = keranjang  # ditulis ulang agar perubahan tersimpan
    flash(f"{indomie['nama']} x{jumlah} masuk ke list pesanan.", "ok")
    return redirect(url_for("menu"))


@app.route("/keranjang")
def keranjang():
    item, total = isi_keranjang()
    return render_template("keranjang.html", item=item, total=total)


@app.post("/keranjang/hapus/<int:urutan>")
def hapus_dari_keranjang(urutan):
    keranjang = ambil_keranjang()
    if 0 <= urutan < len(keranjang):
        keranjang.pop(urutan)
    session["keranjang"] = keranjang
    return redirect(url_for("keranjang"))


@app.post("/pesan")
def pesan():
    item, total = isi_keranjang()
    if not item:
        flash("List pesanan masih kosong. Pilih menu dulu.", "galat")
        return redirect(url_for("menu"))

    nama = request.form.get("nama", "").strip()[:40]
    if not nama:
        flash("Nama pemesan tidak boleh kosong.", "galat")
        return redirect(url_for("keranjang"))

    db = get_db()
    nomor = db.execute(
        f"SELECT COALESCE(MAX(nomor_antrean), 0) + 1 FROM pesanan WHERE {HARI_INI}"
    ).fetchone()[0]
    cur = db.execute(
        "INSERT INTO pesanan (nama_pemesan, nomor_antrean, total, waktu_pesan) "
        "VALUES (?, ?, ?, datetime('now', 'localtime'))", (nama, nomor, total))
    for i in item:
        db.execute(
            "INSERT INTO detail_pesanan (pesanan_id, menu_id, ekstra_id, jumlah, harga_satuan) "
            "VALUES (?, ?, ?, ?, ?)",
            (cur.lastrowid, i["indomie_id"], i["ekstra_id"], i["jumlah"], i["harga"]))
    db.commit()
    file_penjualan_harian(nomor, nama, item, total)  # laporan txt harian

    session.pop("keranjang", None)
    return redirect(url_for("status", nomor=nomor, baru=1))


@app.route("/status")
def status():
    nomor = request.args.get("nomor", "").strip()
    pesanan = detail = None
    if nomor:
        if not nomor.isdigit():
            flash("Nomor antrean harus berupa angka.", "galat")
        else:
            pesanan = cari_pesanan(int(nomor))
            if pesanan is None:
                flash("Nomor antrean tidak ditemukan hari ini.", "galat")
            else:
                detail = ambil_detail(pesanan["id"])
    return render_template("status.html", nomor=nomor, pesanan=pesanan, detail=detail,
                           baru=request.args.get("baru"), langkah=LANGKAH_STATUS)


# ---------- Halaman penjual ----------
def wajib_login_penjual(fungsi):
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        if not session.get("penjual"):
            flash("Masuk dulu sebagai penjual.", "galat")
            return redirect(url_for("login_penjual"))
        return fungsi(*args, **kwargs)
    return pembungkus


@app.route("/penjual/login", methods=["GET", "POST"])
def login_penjual():
    if request.method == "POST":
        if request.form.get("password") == PASSWORD_PENJUAL:
            session["penjual"] = True
            return redirect(url_for("dasbor_penjual"))
        flash("Password salah.", "galat")
    return render_template("login.html")


@app.post("/penjual/keluar")
def keluar_penjual():
    session.pop("penjual", None)
    return redirect(url_for("index"))


@app.route("/penjual")
@wajib_login_penjual
def dasbor_penjual():
    aktif = get_db().execute(
        f"SELECT * FROM pesanan WHERE status != 'selesai' AND {HARI_INI} "
        "ORDER BY nomor_antrean").fetchall()
    pesanan_aktif = [{"p": p, "detail": ambil_detail(p["id"])} for p in aktif]
    return render_template("penjual.html", pesanan_aktif=pesanan_aktif)


@app.post("/penjual/status/<int:nomor>")
@wajib_login_penjual
def ubah_status(nomor):
    pesanan = cari_pesanan(nomor)
    if pesanan is None:
        flash("Nomor antrean tidak ditemukan.", "galat")
    elif pesanan["status"] == "selesai":
        flash("Pesanan ini sudah selesai.", "galat")
    else:
        baru = URUTAN_STATUS[pesanan["status"]]
        db = get_db()
        db.execute("UPDATE pesanan SET status = ? WHERE id = ?", (baru, pesanan["id"]))
        db.commit()
        flash(f"Antrean {nomor}: {pesanan['status']} -> {baru}", "ok")
    return redirect(url_for("dasbor_penjual"))


with app.app_context():
    siapkan_database()

if __name__ == "__main__":
    app.run(debug=True)
