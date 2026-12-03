import os # untuk akses file dan folder
from datetime import datetime

# file disimpan di folder yang sama dengan program
FOLDER = os.path.dirname(os.path.abspath(__file__))

# Menu Indomie dan menu ekstra dipisah
DAFTAR_INDOMIE = {
    1: ("Indomie Goreng", 8000),
    2: ("Indomie Kuah", 8000),
    3: ("Indomie Jumbo", 13000)
}

DAFTAR_EKSTRA = {
    1: ("Ekstra Telur", 4000),
    2: ("Ekstra Kornet", 5000),
    3: ("Ekstra Sayur", 0)
}

# status hanya boleh maju satu langkah: menunggu -> diproses -> selesai
URUTAN_STATUS = {"menunggu": "diproses", "diproses": "selesai"}

password_penjual = "warmindo.pacil"  # contoh password penjual


# --------- Penyimpanan ke file txt (berfungsi sebagai database)
# Satu file per hari: pesanan_yyyy-mm-dd.txt
# Satu baris = satu pesanan, kolom dipisah tanda |
# Format: nomor|nama|waktu|status|total|isi
# isi = beberapa item dipisah ;
# item = namaIndomie:jumlah:ekstra=jumlah,ekstra=jumlah   (tanpa ekstra ditulis -)
# Contoh isi: Indomie Goreng:2:Ekstra Telur=1,Ekstra Kornet=1;Indomie Kuah:1:-
def nama_file_hari_ini():
    return os.path.join(FOLDER, f"pesanan_{datetime.now():%Y-%m-%d}.txt")


# --------- Pembuatan file laporan penjualan harian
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
        for item in daftar_sementara:
            f.write(f"  - {DAFTAR_INDOMIE[item['indomie']][0]} x{item['jumlah']}\n")
            for id_ekstra, jumlah in item["ekstra"].items():
                f.write(f"      + {DAFTAR_EKSTRA[id_ekstra][0]} x{jumlah}\n")
        f.write(f"Total   : {harga_dalam_rupiah(total)}\n")
        f.write("-" * 40 + "\n")


def baca_pesanan():
    daftar = []
    nama_file = nama_file_hari_ini()
    if not os.path.exists(nama_file):  # jika belum ada pesanan hari ini
        return daftar

    with open(nama_file, "r", encoding="utf-8") as f:
        for baris in f:
            baris = baris.strip()
            if baris == "":
                continue
            nomor, nama, waktu, status, total, isi_teks = baris.split("|")
            isi = []
            for potongan in isi_teks.split(";"):
                nama_indomie, jumlah, ekstra_teks = potongan.split(":")
                ekstra = {}
                if ekstra_teks != "-":
                    for e in ekstra_teks.split(","):
                        nama_ekstra, jumlah_ekstra = e.split("=")
                        ekstra[nama_ekstra] = int(jumlah_ekstra)
                isi.append({
                    "indomie": nama_indomie,
                    "jumlah": int(jumlah),
                    "ekstra": ekstra,
                })
            daftar.append({
                "nomor": int(nomor),
                "nama": nama,
                "waktu": waktu,
                "status": status,
                "total": int(total),
                "isi": isi,
            })
    return daftar


def simpan_semua_pesanan(daftar):
    # mode "w" menimpa isi file, jadi semua pesanan ditulis ulang
    with open(nama_file_hari_ini(), "w", encoding="utf-8") as f:
        for p in daftar:
            potongan_item = []
            for item in p["isi"]:
                if item["ekstra"]:
                    potongan_ekstra = []
                    for nama_ekstra, jumlah in item["ekstra"].items():
                        potongan_ekstra.append(f"{nama_ekstra}={jumlah}")
                    ekstra_teks = ",".join(potongan_ekstra)
                else:
                    ekstra_teks = "-"
                potongan_item.append(f"{item['indomie']}:{item['jumlah']}:{ekstra_teks}")
            isi_teks = ";".join(potongan_item)
            f.write(f"{p['nomor']}|{p['nama']}|{p['waktu']}|"
                    f"{p['status']}|{p['total']}|{isi_teks}\n")


def cari_pesanan(daftar, nomor):
    for pesanan in daftar:
        if pesanan["nomor"] == nomor:
            return pesanan
    return None


# ---------- Fungsi bantu ----------
def harga_dalam_rupiah(angka):
    return f"Rp{angka:,}".replace(",", ".")


def tampilkan_daftar_indomie():
    print("\n=== DAFTAR MENU INDOMIE ===")
    for id_indomie, (nama, harga) in DAFTAR_INDOMIE.items():
        print(f"{id_indomie}. {nama} - {harga_dalam_rupiah(harga)}")


def tampilkan_daftar_ekstra():
    print("\n=== DAFTAR MENU EKSTRA ===")
    for id_ekstra, (nama, harga) in DAFTAR_EKSTRA.items():
        print(f"{id_ekstra}. {nama} - {harga_dalam_rupiah(harga)}")


def hitung_total(daftar_sementara):
    # total = harga Indomie x jumlah + harga semua ekstra x jumlahnya
    total = 0
    for item in daftar_sementara:
        total += DAFTAR_INDOMIE[item["indomie"]][1] * item["jumlah"]
        for id_ekstra, jumlah in item["ekstra"].items():
            total += DAFTAR_EKSTRA[id_ekstra][1] * jumlah
    return total


def tampilkan_daftar_sementara(daftar_sementara):
    for item in daftar_sementara:
        nama, harga = DAFTAR_INDOMIE[item["indomie"]]
        print(f"{nama} x{item['jumlah']} = {harga_dalam_rupiah(harga * item['jumlah'])}")
        for id_ekstra, jumlah in item["ekstra"].items():
            nama_ekstra, harga_ekstra = DAFTAR_EKSTRA[id_ekstra]
            print(f"   + {nama_ekstra} x{jumlah} = {harga_dalam_rupiah(harga_ekstra * jumlah)}")
    print(f"Total: {harga_dalam_rupiah(hitung_total(daftar_sementara))}")


def tunggu_kembali():
    while input("\nKetik 0 untuk kembali: ") != "0":
        print("Ketik angka 0 untuk kembali.")


# ---------- Fitur pembeli ----------
def pilih_ekstra(jumlah_indomie):
    # Mengembalikan dict {id_ekstra: jumlah}. Total ekstra tidak boleh
    # melebihi jumlah Indomie (maksimal satu ekstra per porsi).
    ekstra = {}
    sisa = jumlah_indomie  # jumlah ekstra yang masih boleh dipilih

    while sisa > 0:
        tampilkan_daftar_ekstra()
        print(f"Kamu masih bisa memilih {sisa} ekstra (maksimal 1 ekstra per porsi).")
        pilihan = input("Masukkan nomor ekstra (0 = selesai / lewati): ")
        if pilihan == "0":
            break
        if not pilihan.isdigit() or int(pilihan) not in DAFTAR_EKSTRA:
            print("Nomor ekstra tidak ada.")
            continue

        id_ekstra = int(pilihan)
        nama_ekstra = DAFTAR_EKSTRA[id_ekstra][0]
        try:
            jumlah = int(input(f"Jumlah {nama_ekstra} (0 = batal): "))
        except ValueError:
            print("Jumlah harus berupa angka.")
            continue

        if jumlah == 0:
            print("Dibatalkan.")
            continue
        if jumlah < 0:
            print("Jumlah harus lebih dari nol.")
            continue
        if jumlah > sisa:
            print(f"Jumlah ekstra melebihi batas. Maksimal {sisa} lagi.")
            continue

        ekstra[id_ekstra] = ekstra.get(id_ekstra, 0) + jumlah
        sisa -= jumlah
        print(f"Ditambahkan: {nama_ekstra} x{jumlah}")

    return ekstra


def buat_pesanan_baru(daftar_sementara):
    while True:
        tampilkan_daftar_indomie()
        pilihan = input("\nMasukkan nomor Indomie yang ingin dipesan (0 = kembali): ")
        if pilihan == "0":
            return
        if not pilihan.isdigit() or int(pilihan) not in DAFTAR_INDOMIE:
            print("Nomor menu tidak ada.")
            continue

        id_indomie = int(pilihan)
        nama = DAFTAR_INDOMIE[id_indomie][0]
        try:
            jumlah = int(input(f"Jumlah {nama} (0 = batal): "))
        except ValueError:
            print("Jumlah harus berupa angka.")
            continue

        if jumlah == 0:
            print("Dibatalkan.")
            continue
        if jumlah < 0:
            print("Jumlah harus lebih dari nol.")
            continue

        # menu ekstra baru muncul setelah jumlah Indomie dimasukkan
        ekstra = pilih_ekstra(jumlah)

        daftar_sementara.append({
            "indomie": id_indomie,
            "jumlah": jumlah,
            "ekstra": ekstra,
        })
        print(f"Ditambahkan: {nama} x{jumlah}")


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
    nama = nama.replace("|", "-")  # tanda | dipakai sebagai pemisah kolom di file

    daftar = baca_pesanan()
    nomor = len(daftar) + 1  # file baru tiap hari, jadi nomor mulai dari 1 lagi

    # ubah id menu menjadi nama menu supaya mudah disimpan ke file
    isi = []
    for item in daftar_sementara:
        ekstra = {}
        for id_ekstra, jumlah in item["ekstra"].items():
            ekstra[DAFTAR_EKSTRA[id_ekstra][0]] = jumlah
        isi.append({
            "indomie": DAFTAR_INDOMIE[item["indomie"]][0],
            "jumlah": item["jumlah"],
            "ekstra": ekstra,
        })
    total = hitung_total(daftar_sementara)

    daftar.append({
        "nomor": nomor,
        "nama": nama,
        "waktu": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": "menunggu",
        "total": total,
        "isi": isi,
    })
    simpan_semua_pesanan(daftar)
    file_penjualan_harian(nomor, nama, daftar_sementara, total)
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

        pesanan = cari_pesanan(baca_pesanan(), int(nomor))
        if pesanan is None:
            print("Nomor antrean tidak ditemukan.")
        else:
            if pesanan['status'] == "selesai":
                print(f"Antrean {pesanan['nomor']} a.n. {pesanan['nama']}: {pesanan['status']}.")
                print("Segera ambil pesanan dan lakukan pembayaran di kantin")
            else:
                print(f"Antrean {pesanan['nomor']} a.n. {pesanan['nama']}: {pesanan['status']}")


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
    ada = False
    for p in baca_pesanan():
        if p["status"] != "selesai":
            ada = True
            print(f"\nAntrean {p['nomor']} - {p['nama']} [{p['status']}]")
            for item in p["isi"]:
                print(f"  {item['indomie']} x{item['jumlah']}")
                for nama_ekstra, jumlah in item["ekstra"].items():
                    print(f"     + {nama_ekstra} x{jumlah}")
            print(f"  Total: {harga_dalam_rupiah(p['total'])}")
    if not ada:
        print("Tidak ada pesanan yang sedang aktif.")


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

        daftar = baca_pesanan()
        pesanan = cari_pesanan(daftar, int(nomor))
        if pesanan is None:
            print("Nomor antrean tidak ditemukan.")
            continue
        if pesanan["status"] == "selesai":
            print("Pesanan ini sudah selesai.")
            continue

        status_lama = pesanan["status"]
        pesanan["status"] = URUTAN_STATUS[status_lama]  # mengubah isi daftar juga
        simpan_semua_pesanan(daftar)
        print(f"Antrean {pesanan['nomor']}: {status_lama} -> {pesanan['status']}")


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
    daftar_sementara = []  # belum disimpan ke file sampai pembeli konfirmasi pemesanan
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


main()
