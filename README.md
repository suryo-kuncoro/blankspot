# Blankspot Detection - Plantation

Aplikasi desktop portabel untuk mendeteksi otomatis areal kosong (blankspot)
yang berpotensi untuk sisip pada blok kebun sawit. Berjalan sepenuhnya
open-source (geopandas + shapely + Tkinter) — **tidak butuh ArcGIS Pro atau
lisensi apa pun** di komputer pengguna akhir.

**Branding:** Fawaid Corp. — muncul di judul window, footer GUI, icon exe,
dan sebagai field `created_by` pada setiap output yang dihasilkan.

## Struktur project

```
blankspot-app/
├── app/
│   ├── core.py        # 5-stage geoprocessing pipeline (geopandas/shapely)
│   ├── smoothing.py   # smoothing poligon (Chaikin, pengganti PAEK)
│   ├── gui.py          # GUI desktop (Tkinter) + branding Fawaid Corp.
│   └── assets/
│       ├── icon.ico    # icon exe & window
│       └── icon.png
├── main.py             # entry point
├── requirements.txt
└── .github/workflows/build.yml   # auto-build .exe via GitHub Actions
```

## Input & parameter

| Input | Keterangan |
|---|---|
| **AOI Polygon** | batas blok/plantation |
| **Tree Point** | titik pohon sawit |
| **Infrastructure buffer (Optional)** | **polygon** jalan/sungai; kalau kosong, Stage 1 dilewati |

| Parameter (Adjust Parameter) | Keterangan |
|---|---|
| **Distance Trees (m)** | jarak antar pohon |
| **Infrastructure buffer (Optional) (m)** | default 3; muncul otomatis hanya saat polygon infrastruktur diisi, polygon di-buffer sebesar nilai ini lalu di-erase dari AOI |
| **Minimum Area Detected (m²)** | luas minimum polygon blankspot |

Nilai turunan otomatis dari Distance Trees:

- buffer tree point = Distance Trees ÷ 2
- shrink = buffer tree point
- grow = buffer tree point − 0,30 m
- iterasi smoothing = 2 (tetap, tidak ditampilkan)

## Alur 5 stage

1. (Opsional) Buffer polygon infrastruktur → erase dari AOI → `aoi_erased`
2. Buffer tree point → erase dari `aoi_erased` → `blankspot1`
3. Shrink → grow → explode multipart → `blankspot2`
4. Smoothing → hitung luas → filter Minimum Area Detected → `blankspot3`
5. Identity dengan AOI → `blankspot_final`

Tombol **Running Program** menampilkan log detail per tahap (parameter turunan,
jumlah fitur, CRS, luas tiap tahap, polygon lolos/dibuang, waktu proses).

## Menjalankan dari source (dev/testing)

```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
python main.py
```

## Build manual jadi .exe (lokal, Windows)

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name BlankspotDetection ^
  --icon app/assets/icon.ico --add-data "app/assets;app/assets" ^
  --collect-all fiona --collect-all pyogrio --collect-all pyproj ^
  --collect-all shapely --collect-all geopandas main.py
```

Hasilnya ada di `dist/BlankspotDetection.exe` — file tunggal, portabel,
tinggal disalin ke PC lain tanpa instalasi Python maupun ArcGIS.

> **Catatan penting:** stack geopandas/fiona/pyproj punya banyak file data
> (GDAL data, `proj.db`, driver OpenFileGDB) yang sering tidak otomatis
> ter-bundle oleh PyInstaller. Flag `--collect-all` di atas menangani
> sebagian besar kasus. Kalau exe jalan tapi error saat baca `.gdb` atau
> reprojection, biasanya solusinya menambah `--add-data` untuk folder data
> GDAL/PROJ secara eksplisit (lokasinya bisa dicek lewat
> `python -c "import pyproj; print(pyproj.datadir.get_data_dir())"`).

## Deploy otomatis lewat GitHub

1. Push project ini ke repo GitHub baru.
2. Setiap kali kamu buat tag versi baru, GitHub Actions otomatis build exe
   dan mem-publish-nya ke halaman **Releases**:

   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```
3. User tinggal download `BlankspotDetection.exe` dari halaman Releases —
   tidak perlu clone repo, install Python, atau ArcGIS.
4. Workflow juga bisa di-trigger manual lewat tab **Actions → Build
   Portable EXE → Run workflow** tanpa perlu tag.

## Format input yang didukung

- Shapefile (`.shp`)
- File Geodatabase (`.gdb`) — dibaca read-only lewat driver `OpenFileGDB`
  bawaan GDAL (via `fiona`), tanpa perlu ArcGIS terpasang. Tombol `.gdb` membuka
  dialog daftar feature class di dalam geodatabase (dengan tipe geometri) untuk dipilih.

## Output

Default disimpan sebagai GeoPackage (`.gpkg`) — satu file, tidak ada batas
panjang nama field seperti Shapefile. Bisa juga dipilih `.shp` langsung
dari dialog **Save As**.

## Peringatan Windows saat pertama kali dibuka ("Unknown publisher")

Saat `.exe` pertama kali dijalankan, Windows SmartScreen bisa menampilkan
**"Windows protected your PC / Unknown publisher"**. Ini terjadi karena
`.exe` belum ditandatangani sertifikat code signing, bukan karena ada masalah
pada aplikasinya.

**Cara user membukanya:** klik **More info → Run anyway**. Atau klik kanan file
`.exe` → **Properties** → centang **Unblock** → OK (lakukan sebelum membuka).

**Solusi permanen (di sisi developer):**

1. Beli sertifikat code signing (OV atau EV) atas nama Fawaid Corp.
   Sertifikat EV langsung menghilangkan peringatan; OV butuh reputasi
   download yang terbentuk seiring waktu.
2. Ubah file `.pfx` jadi base64, lalu simpan di GitHub **Settings → Secrets and
   variables → Actions** dengan nama `CODESIGN_PFX_BASE64` dan
   `CODESIGN_PFX_PASSWORD`. Workflow `build.yml` otomatis menandatangani exe
   saat secret tersedia (tanpa secret, step ini dilewati).

Metadata exe (`version_info.txt`) sudah mengisi **Company = Fawaid Corp.**,
nama produk, dan versi di Properties → Details. Ini membuat file tampak
profesional, tetapi **tidak** menghilangkan peringatan SmartScreen. Hanya
code signing yang menghilangkannya.

Untuk update versi, ubah angka `1.0.0.0` di `version_info.txt` sebelum
membuat tag baru.
