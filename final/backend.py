import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (  # pyright: ignore[reportMissingImports]
    Flask, flash, g, jsonify, redirect, render_template, request, session, url_for
)

FOLDER = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(FOLDER, "warmindo_express.db")
PASSWORD_PENJUAL = os.environ.get("PASSWORD_PENJUAL", "warmindo.pacil") # hanya untuk contoh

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
    ("Indomie Goreng Ori", 8000, "indomie", "goreng", 20),
    ("Indomie Goreng Aceh", 8000, "indomie", "goreng", 20),
    ("Indomie Goreng Rendang", 8000, "indomie", "goreng", 20),
    ("Indomie Goreng Cabe Hijau", 8000, "indomie", "goreng", 20),
    ("Indomie Goreng Ayam Geprek", 8000, "indomie", "goreng", 20),
    ("Indomie Kuah Kari Ayam", 8000, "indomie", "kuah", 20),
    ("Indomie Kuah Soto Mie", 8000, "indomie", "kuah", 20),
    ("Indomie Kuah Ayam Bawang", 8000, "indomie", "kuah", 20),
    ("Indomie Goreng Jumbo Spesial", 13000, "indomie", "jumbo", 20),
    ("Indomie Goreng Jumbo Rendang", 13000, "indomie", "jumbo", 20),
    ("Ekstra Keju", 3000, "ekstra", "", 20),
    ("Ekstra Kornet", 5000, "ekstra", "", 20),
    ("Ekstra Telur", 4000, "ekstra", "", 20),
    ("Polos", 0, "ekstra", "", 999),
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
                   "ubah_jumlah_keranjang", "hapus_dari_keranjang", "pesan", "status"}
HALAMAN_PENJUAL = {"login_penjual", "keluar_penjual", "dasbor_penjual", "ubah_status",
                   "laporan_penjual", "kelola_menu", "tambah_menu", "ubah_menu",
                   "ubah_stok_menu", "hapus_menu"}

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(24)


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
        jenis TEXT NOT NULL,           -- 'indomie' atau 'ekstra'
        kategori TEXT NOT NULL DEFAULT '',
        stok INTEGER NOT NULL DEFAULT 20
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
        ekstra_id INTEGER NOT NULL REFERENCES menu(id), -- ekstra utama (untuk FK)
        ekstra_teks TEXT NOT NULL DEFAULT '',           -- gabungan nama ekstra
        catatan TEXT NOT NULL DEFAULT '',
        jumlah INTEGER NOT NULL,
        harga_satuan INTEGER NOT NULL
    );
    """)

    kolom_menu = {k[1] for k in db.execute("PRAGMA table_info(menu)")}
    if "kategori" not in kolom_menu:
        db.execute("ALTER TABLE menu ADD COLUMN kategori TEXT NOT NULL DEFAULT ''")
        for m in db.execute("SELECT id, nama FROM menu WHERE jenis = 'indomie'").fetchall():
            nama_l = m["nama"].lower()
            kat = "jumbo" if "jumbo" in nama_l else ("kuah" if "kuah" in nama_l else "goreng")
            db.execute("UPDATE menu SET kategori = ? WHERE id = ?", (kat, m["id"]))
    if "stok" not in kolom_menu:
        db.execute("ALTER TABLE menu ADD COLUMN stok INTEGER NOT NULL DEFAULT 20")
        db.execute("UPDATE menu SET stok = 999 WHERE nama = 'Polos'")

    kolom_detail = {k[1] for k in db.execute("PRAGMA table_info(detail_pesanan)")}
    if "ekstra_teks" not in kolom_detail:
        db.execute("ALTER TABLE detail_pesanan ADD COLUMN ekstra_teks TEXT NOT NULL DEFAULT ''")
    if "catatan" not in kolom_detail:
        db.execute("ALTER TABLE detail_pesanan ADD COLUMN catatan TEXT NOT NULL DEFAULT ''")

    if db.execute("SELECT COUNT(*) FROM menu").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO menu (nama, harga, jenis, kategori, stok) VALUES (?, ?, ?, ?, ?)",
            MENU_AWAL,
        )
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
        """SELECT m.nama,
                  COALESCE(NULLIF(d.ekstra_teks, ''), e.nama) AS ekstra,
                  d.jumlah,
                  d.catatan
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
    # penjual yang masih login tidak boleh membuka halaman pembeli (harus keluar dulu)
    if session.get("penjual") and request.endpoint in HALAMAN_PEMBELI:
        flash("Keluar dulu dari akun penjual untuk memesan sebagai pembeli.", "galat")
        return redirect(url_for("dasbor_penjual"))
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
            if i["catatan"]:
                f.write(f"      Catatan: {i['catatan']}\n")
        f.write(f"Total   : {rupiah(total)}\n")
        f.write("-" * 40 + "\n")


# ---------- Keranjang (disimpan di session, bukan di database) ----------
# session["keranjang"] = [{"i": id indomie, "e": [id ekstra, ...], "j": jumlah, "c": catatan}, ...]
# satu baris = satu menu indomie beserta ekstranya (submenu), bukan dua menu terpisah
def ambil_keranjang():
    keranjang = session.get("keranjang", [])
    if not isinstance(keranjang, list):
        return []
    hasil = []
    for baris in keranjang:
        if not isinstance(baris, dict) or "i" not in baris or "j" not in baris:
            continue
        ekstra_raw = baris.get("e", [])
        if isinstance(ekstra_raw, int):
            ekstra_ids = [ekstra_raw]
        elif isinstance(ekstra_raw, list):
            ekstra_ids = [eid for eid in ekstra_raw if isinstance(eid, int)]
        else:
            ekstra_ids = []
        hasil.append({
            "i": baris["i"],
            "e": ekstra_ids,
            "j": baris["j"],
            "c": baris.get("c", ""),
        })
    return hasil


def isi_keranjang():
    item, total = [], 0
    for urutan, baris in enumerate(ambil_keranjang()):
        indomie = ambil_item(baris["i"])
        ekstra_list = [ambil_item(eid) for eid in baris["e"]]
        ekstra_list = [e for e in ekstra_list if e is not None]
        if indomie is None or not ekstra_list:
            continue
        harga_satuan = indomie["harga"] + sum(e["harga"] for e in ekstra_list)
        subtotal = harga_satuan * baris["j"]
        ekstra_nama = ", ".join(e["nama"] for e in ekstra_list)
        item.append({
            "id": urutan,
            "nama": indomie["nama"],
            "ekstra": ekstra_nama,
            "catatan": baris.get("c", ""),
            "indomie_id": indomie["id"],
            "ekstra_ids": [e["id"] for e in ekstra_list],
            "jumlah": baris["j"],
            "harga": harga_satuan,
            "subtotal": subtotal,
        })
        total += subtotal
    return item, total


def cek_stok_keranjang(keranjang):
    """Periksa apakah total jumlah per item di keranjang masih mencukupi stok."""
    kebutuhan = {}
    for baris in keranjang:
        kebutuhan[baris["i"]] = kebutuhan.get(baris["i"], 0) + baris["j"]
        for eid in baris["e"]:
            kebutuhan[eid] = kebutuhan.get(eid, 0) + baris["j"]
    for menu_id, butuh in kebutuhan.items():
        m = ambil_item(menu_id)
        if m is None:
            return "Salah satu menu tidak ditemukan."
        if m["jenis"] == "ekstra" and m["harga"] == 0 and m["nama"].lower() == "polos":
            continue
        if m["stok"] <= 0:
            return f"Stok {m['nama']} sedang habis."
        if butuh > m["stok"]:
            return f"Stok {m['nama']} hanya tersisa {m['stok']}."
    return None


def jumlah_valid(teks):
    return teks.isdigit() and 1 <= int(teks) <= 99


# ---------- Halaman pembeli ----------
@app.route("/")
def index():
    # beranda hanya bisa dibuka setelah keluar dulu dari peran yang sedang dipakai
    if session.get("penjual"):
        return redirect(url_for("dasbor_penjual"))
    if session.get("peran") == "pembeli":
        return redirect(url_for("menu"))
    return render_template("index.html")


@app.post("/keluar")
def keluar_pembeli():
    # keluar dari mode pembeli: kosongkan list pesanan lalu kembali ke beranda
    session.pop("keranjang", None)
    session.pop("peran", None)
    return redirect(url_for("index"))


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
    if indomie["stok"] <= 0:
        flash(f"Stok {indomie['nama']} sedang habis.", "galat")
        return redirect(url_for("menu"))
    if int(jumlah) > indomie["stok"]:
        flash(f"Stok {indomie['nama']} hanya tersisa {indomie['stok']}.", "galat")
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

    # ekstra boleh dipilih lebih dari satu; jika kosong atau hanya Polos, pakai Polos
    id_ekstra_list = request.form.getlist("ekstra")
    ekstra_dipilih = []
    for eid in id_ekstra_list:
        if eid.isdigit():
            e = ambil_item(int(eid), "ekstra")
            if e is not None:
                ekstra_dipilih.append(e)

    topping = [e for e in ekstra_dipilih if not (e["harga"] == 0 and e["nama"].lower() == "polos")]
    if topping:
        ekstra_terpilih = topping
    else:
        polos = next((e for e in ambil_menu("ekstra") if e["nama"].lower() == "polos"), None)
        if polos is None:
            flash("Pilih ekstra dulu.", "galat")
            return redirect(url_for("pilih_ekstra", indomie_id=indomie["id"], jumlah=jumlah))
        ekstra_terpilih = [polos]

    ekstra_ids = sorted({e["id"] for e in ekstra_terpilih})
    catatan = request.form.get("catatan", "").strip()[:100]

    keranjang = ambil_keranjang()
    # simulasi keranjang baru untuk validasi stok sebelum disimpan
    keranjang_baru = [dict(b) for b in keranjang]
    for baris in keranjang_baru:
        if baris["i"] == indomie["id"] and sorted(baris["e"]) == ekstra_ids and baris["c"] == catatan:
            baris["j"] = min(baris["j"] + jumlah, 99)
            break
    else:
        keranjang_baru.append({"i": indomie["id"], "e": ekstra_ids, "j": jumlah, "c": catatan})

    galat_stok = cek_stok_keranjang(keranjang_baru)
    if galat_stok:
        flash(galat_stok, "galat")
        return redirect(url_for("pilih_ekstra", indomie_id=indomie["id"], jumlah=jumlah))

    session["keranjang"] = keranjang_baru
    flash(f"{indomie['nama']} x{jumlah} masuk ke list pesanan.", "ok")
    return redirect(url_for("menu"))


@app.route("/keranjang")
def keranjang():
    item, total = isi_keranjang()
    return render_template("keranjang.html", item=item, total=total)


@app.post("/keranjang/ubah/<int:urutan>")
def ubah_jumlah_keranjang(urutan):
    keranjang = ambil_keranjang()
    if 0 <= urutan < len(keranjang):
        aksi = request.form.get("aksi")
        if aksi == "kurang":
            if keranjang[urutan]["j"] > 1:
                keranjang[urutan]["j"] -= 1
            else:
                keranjang.pop(urutan)
            session["keranjang"] = keranjang
        elif aksi == "tambah":
            keranjang_baru = [dict(b) for b in keranjang]
            if keranjang_baru[urutan]["j"] < 99:
                keranjang_baru[urutan]["j"] += 1
                galat_stok = cek_stok_keranjang(keranjang_baru)
                if galat_stok:
                    flash(galat_stok, "galat")
                else:
                    session["keranjang"] = keranjang_baru
    return redirect(url_for("keranjang"))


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

    galat_stok = cek_stok_keranjang(ambil_keranjang())
    if galat_stok:
        flash(galat_stok, "galat")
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
            "INSERT INTO detail_pesanan "
            "(pesanan_id, menu_id, ekstra_id, ekstra_teks, catatan, jumlah, harga_satuan) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cur.lastrowid, i["indomie_id"], i["ekstra_ids"][0],
             i["ekstra"], i["catatan"], i["jumlah"], i["harga"]))
        db.execute("UPDATE menu SET stok = MAX(0, stok - ?) WHERE id = ?",
                   (i["jumlah"], i["indomie_id"]))
        for eid in i["ekstra_ids"]:
            e = ambil_item(eid)
            if e and not (e["harga"] == 0 and e["nama"].lower() == "polos"):
                db.execute("UPDATE menu SET stok = MAX(0, stok - ?) WHERE id = ?",
                           (i["jumlah"], eid))
    db.commit()

    session.pop("keranjang", None)
    return redirect(url_for("status", nomor=nomor, baru=1))


@app.route("/status")
def status():
    db = get_db()
    antrean_aktif = db.execute(
        f"SELECT nomor_antrean, status FROM pesanan WHERE status != 'selesai' AND {HARI_INI} "
        "ORDER BY nomor_antrean ASC"
    ).fetchall()
    antrean_selesai = db.execute(
        f"SELECT nomor_antrean, status FROM pesanan WHERE status = 'selesai' AND {HARI_INI} "
        "ORDER BY nomor_antrean DESC LIMIT 5"
    ).fetchall()
    return render_template("status.html",
                           antrean_aktif=antrean_aktif,
                           antrean_selesai=antrean_selesai,
                           nomor=request.args.get("nomor", "").strip(),
                           baru=request.args.get("baru"))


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
    session.pop("peran", None)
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
        if baru == "selesai":
            detail = ambil_detail(pesanan["id"])
            file_penjualan_harian(nomor, pesanan["nama_pemesan"], detail, pesanan["total"])
        flash(f"Antrean {nomor}: {pesanan['status']} -> {baru}", "ok")
    return redirect(url_for("dasbor_penjual"))


@app.route("/penjual/menu")
@wajib_login_penjual
def kelola_menu():
    return render_template("kelola_menu.html",
                           daftar_indomie=ambil_menu("indomie"),
                           daftar_ekstra=ambil_menu("ekstra"))


@app.post("/penjual/menu/tambah")
@wajib_login_penjual
def tambah_menu():
    nama = request.form.get("nama", "").strip()[:60]
    harga_teks = request.form.get("harga", "").strip()
    stok_teks = request.form.get("stok", "").strip()
    jenis = request.form.get("jenis", "indomie")
    kategori = request.form.get("kategori", "goreng") if jenis == "indomie" else ""

    if not nama or not harga_teks.isdigit() or not stok_teks.isdigit():
        flash("Nama, harga, dan stok harus diisi dengan benar.", "galat")
        return redirect(url_for("kelola_menu"))
    if jenis not in ("indomie", "ekstra"):
        flash("Jenis menu tidak valid.", "galat")
        return redirect(url_for("kelola_menu"))
    if jenis == "indomie" and kategori not in ("goreng", "kuah", "jumbo"):
        kategori = "goreng"

    db = get_db()
    db.execute(
        "INSERT INTO menu (nama, harga, jenis, kategori, stok) VALUES (?, ?, ?, ?, ?)",
        (nama, int(harga_teks), jenis, kategori, int(stok_teks)),
    )
    db.commit()
    flash(f"Menu '{nama}' berhasil ditambahkan.", "ok")
    return redirect(url_for("kelola_menu"))


@app.post("/penjual/menu/ubah/<int:menu_id>")
@wajib_login_penjual
def ubah_menu(menu_id):
    item = ambil_item(menu_id)
    if item is None:
        flash("Menu tidak ditemukan.", "galat")
        return redirect(url_for("kelola_menu"))

    nama = request.form.get("nama", "").strip()[:60] or item["nama"]
    harga_teks = request.form.get("harga", "").strip()
    stok_teks = request.form.get("stok", "").strip()
    is_fetch = request.headers.get("X-Requested-With") == "fetch"
    if not harga_teks.isdigit() or not stok_teks.isdigit():
        if is_fetch:
            return jsonify({"ok": False, "pesan": "Harga dan stok harus berupa angka."}), 400
        flash("Harga dan stok harus berupa angka.", "galat")
        return redirect(url_for("kelola_menu"))

    kategori = item["kategori"]
    if item["jenis"] == "indomie":
        kat_baru = request.form.get("kategori", item["kategori"])
        if kat_baru in ("goreng", "kuah", "jumbo"):
            kategori = kat_baru

    db = get_db()
    db.execute(
        "UPDATE menu SET nama = ?, harga = ?, kategori = ?, stok = ? WHERE id = ?",
        (nama, int(harga_teks), kategori, int(stok_teks), menu_id),
    )
    db.commit()
    if is_fetch:
        return jsonify({"ok": True, "pesan": f"Menu '{nama}' berhasil diperbarui."})
    flash(f"Menu '{nama}' berhasil diperbarui.", "ok")
    return redirect(url_for("kelola_menu"))


@app.post("/penjual/menu/stok/<int:menu_id>")
@wajib_login_penjual
def ubah_stok_menu(menu_id):
    item = ambil_item(menu_id)
    if item is None:
        return jsonify({"ok": False, "pesan": "Menu tidak ditemukan."}), 404

    stok_teks = request.form.get("stok", "").strip()
    if not stok_teks.isdigit():
        return jsonify({"ok": False, "pesan": "Stok harus berupa angka non-negatif."}), 400

    stok_baru = int(stok_teks)
    db = get_db()
    db.execute("UPDATE menu SET stok = ? WHERE id = ?", (stok_baru, menu_id))
    db.commit()
    return jsonify({
        "ok": True,
        "stok": stok_baru,
        "pesan": f"Stok '{item['nama']}' diperbarui menjadi {stok_baru}.",
    })


@app.post("/penjual/menu/hapus/<int:menu_id>")
@wajib_login_penjual
def hapus_menu(menu_id):
    item = ambil_item(menu_id)
    if item is None:
        flash("Menu tidak ditemukan.", "galat")
        return redirect(url_for("kelola_menu"))
    if item["jenis"] == "ekstra" and item["nama"].lower() == "polos":
        flash("Ekstra Polos tidak dapat dihapus.", "galat")
        return redirect(url_for("kelola_menu"))

    db = get_db()
    dipakai = db.execute(
        "SELECT COUNT(*) FROM detail_pesanan WHERE menu_id = ? OR ekstra_id = ?",
        (menu_id, menu_id),
    ).fetchone()[0]
    if dipakai > 0:
        flash("Menu sudah ada di riwayat pesanan, ubah stok menjadi 0 jika habis.", "galat")
        return redirect(url_for("kelola_menu"))

    db.execute("DELETE FROM menu WHERE id = ?", (menu_id,))
    db.commit()
    flash(f"Menu '{item['nama']}' berhasil dihapus.", "ok")
    return redirect(url_for("kelola_menu"))


@app.route("/penjual/laporan")
@wajib_login_penjual
def laporan_penjual():
    # laporan satu hari (default hari ini); semua pesanan hari itu dihitung
    hari_ini = datetime.now().strftime("%Y-%m-%d")
    tanggal = request.args.get("tanggal", hari_ini)
    try:
        datetime.strptime(tanggal, "%Y-%m-%d")
    except ValueError:
        flash("Format tanggal tidak valid.", "galat")
        tanggal = hari_ini

    db = get_db()
    baris = db.execute(
        "SELECT * FROM pesanan WHERE date(waktu_pesan) = ? ORDER BY nomor_antrean",
        (tanggal,)).fetchall()
    daftar = [{"p": p, "detail": ambil_detail(p["id"]), "jam": p["waktu_pesan"][11:16]}
              for p in baris]
    omzet = sum(p["total"] for p in baris)

    # porsi terjual per varian indomie dan per ekstra
    per_menu = db.execute(
        """SELECT m.nama, SUM(d.jumlah) AS porsi
           FROM detail_pesanan d
           JOIN pesanan p ON p.id = d.pesanan_id
           JOIN menu m ON m.id = d.menu_id
           WHERE date(p.waktu_pesan) = ?
           GROUP BY m.id ORDER BY porsi DESC, m.nama""", (tanggal,)).fetchall()
    ekstra_rows = db.execute(
        """SELECT COALESCE(NULLIF(d.ekstra_teks, ''), e.nama) AS ekstra, d.jumlah
           FROM detail_pesanan d
           JOIN pesanan p ON p.id = d.pesanan_id
           JOIN menu e ON e.id = d.ekstra_id
           WHERE date(p.waktu_pesan) = ?""", (tanggal,)).fetchall()
    hitung_ekstra = {}
    for row in ekstra_rows:
        for nama_ekstra in row["ekstra"].split(","):
            nama_bersih = nama_ekstra.strip()
            if nama_bersih:
                hitung_ekstra[nama_bersih] = hitung_ekstra.get(nama_bersih, 0) + row["jumlah"]
    per_ekstra = [
        {"nama": nama, "porsi": porsi}
        for nama, porsi in sorted(hitung_ekstra.items(), key=lambda x: (-x[1], x[0]))
    ]
    total_porsi = sum(x["porsi"] for x in per_menu)

    return render_template("laporan.html", tanggal=tanggal, hari_ini=hari_ini,
                           daftar=daftar, omzet=omzet, total_porsi=total_porsi,
                           per_menu=per_menu, per_ekstra=per_ekstra)


with app.app_context():
    siapkan_database()

if __name__ == "__main__":
    app.run(debug=True)
