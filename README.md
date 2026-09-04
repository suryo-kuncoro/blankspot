# Blankspot Detection - Kebun Sawit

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

## Alur 5 stage (sama seperti spesifikasi awal)

1. Buffer jalan/sungai → erase dari AOI → `aoi_erased`
2. Buffer titik sawit → erase dari `aoi_erased` → `blankspot1`
3. Shrink (buffer negatif) → grow (buffer positif) → explode multipart → `blankspot2`
4. Smoothing (Chaikin) → hitung luas → filter luas minimal → `blankspot3`
5. Identity dengan AOI → `blankspot_final`

Semua jarak buffer, iterasi smoothing, dan luas minimal bisa diatur langsung
dari GUI.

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
  bawaan GDAL (via `fiona`), tanpa perlu ArcGIS terpasang. Saat memilih
  `.gdb` di GUI, daftar layer di dalamnya otomatis muncul di dropdown.

## Output

Default disimpan sebagai GeoPackage (`.gpkg`) — satu file, tidak ada batas
panjang nama field seperti Shapefile. Bisa juga dipilih `.shp` langsung
dari dialog Save.
