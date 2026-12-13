# -*- coding: utf-8 -*-
"""
Blankspot Detection - Plantation (open-source, tanpa arcpy)
===========================================================
Input  : AOI polygon, Tree Point, Infrastructure buffer polygon (opsional)
Output : polygon blankspot (areal kosong potensi sisip)

Parameter yang diatur user:
    - Distance Trees (m)              : jarak antar pohon
    - Infrastructure buffer (m)       : opsional, hanya bila polygon infrastruktur diisi
    - Minimum Area Detected (m2)
Infrastructure buffer (opsional) berupa POLYGON (jalan/sungai); polygon di-buffer
sebesar Infrastructure buffer (m), default 3, lalu di-erase dari AOI.

Nilai turunan otomatis dari Distance Trees:
    - buffer titik = Distance Trees / 2
    - shrink       = buffer titik
    - grow         = buffer titik - 0.30 m
Iterasi smoothing tetap 2 (tidak ditampilkan di GUI).

Alur:
    1. (opsional) buffer polygon infrastruktur -> erase dari AOI -> aoi_erased
    2. buffer titik -> erase dari aoi_erased                    -> blankspot1
    3. shrink (-) -> grow (+) -> explode multipart              -> blankspot2
    4. smoothing -> hitung luas -> filter luas minimum          -> blankspot3
    5. identity dengan AOI                                        -> blankspot_final
"""

import time
from dataclasses import dataclass

import geopandas as gpd
from shapely.ops import unary_union

from .smoothing import smooth_geodataframe

BRAND_NAME = "Fawaid Corp."
SMOOTH_ITERATIONS = 2      # tetap, tidak ditampilkan di GUI
GROW_REDUCTION_M = 0.30    # grow = buffer titik - 30 cm


@dataclass
class BlankspotConfig:
    distance_trees_m: float = 10.0
    infra_buffer_m: float = 3.0   # hanya dipakai bila polygon infrastruktur diisi
    min_area_m2: float = 50.0
    smooth_iterations: int = SMOOTH_ITERATIONS

    @property
    def buffer_point_m(self):
        return self.distance_trees_m / 2.0

    @property
    def shrink_m(self):
        return self.buffer_point_m

    @property
    def grow_m(self):
        return max(self.buffer_point_m - GROW_REDUCTION_M, 0.0)


# ------------------------------------------------------------
# I/O helpers
# ------------------------------------------------------------
def load_layer(path, layer=None):
    """Baca shapefile (.shp) atau feature class dari File Geodatabase (.gdb)."""
    gdf = gpd.read_file(path, layer=layer) if layer else gpd.read_file(path)
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()
    gdf["geometry"] = gdf.geometry.make_valid()
    return gdf.reset_index(drop=True)


def ensure_projected(gdf):
    """CRS geografis (derajat) -> reproject otomatis ke UTM agar buffer dalam meter."""
    if gdf.crs is None:
        raise ValueError("Layer tidak memiliki CRS terdefinisi — cek data sumber.")
    if gdf.crs.is_geographic:
        return gdf.to_crs(gdf.estimate_utm_crs())
    return gdf


def save_output(gdf, out_path, brand=BRAND_NAME):
    """Simpan sebagai GeoPackage (default) atau Shapefile + field watermark."""
    gdf = gdf.copy()
    gdf["created_by"] = brand

    if out_path.lower().endswith(".shp"):
        gdf.to_file(out_path, driver="ESRI Shapefile")
        return out_path
    if not out_path.lower().endswith(".gpkg"):
        out_path += ".gpkg"
    gdf.to_file(out_path, driver="GPKG")
    return out_path


def _area_ha(gdf):
    return float(gdf.geometry.area.sum()) / 10000.0


def _check_geom(gdf, expected, name):
    types = sorted(set(gdf.geom_type))
    ok = any(expected in t for t in types)
    if not ok:
        raise ValueError(f"Layer '{name}' bertipe {types}, diharapkan {expected}.")
    return types


# ------------------------------------------------------------
# STAGES
# ------------------------------------------------------------
def stage1_erase_infrastructure(aoi, infra, buffer_m):
    infra_geom = unary_union(infra.geometry)
    if buffer_m > 0:
        infra_geom = infra_geom.buffer(buffer_m)
    erased = unary_union(aoi.geometry).difference(infra_geom)
    return gpd.GeoDataFrame(geometry=[erased], crs=aoi.crs)


def stage2_erase_points(aoi_erased, point, buffer_m):
    pt_buf = unary_union(point.buffer(buffer_m))
    erased = unary_union(aoi_erased.geometry).difference(pt_buf)
    return gpd.GeoDataFrame(geometry=[erased], crs=aoi_erased.crs)


def stage3_shrink_grow_explode(blankspot1, shrink_m, grow_m):
    shrunk = unary_union(blankspot1.geometry).buffer(-abs(shrink_m))
    grown = shrunk.buffer(grow_m)
    gdf = gpd.GeoDataFrame(geometry=[grown], crs=blankspot1.crs)
    exploded = gdf.explode(index_parts=False).reset_index(drop=True)
    return exploded[~exploded.geometry.is_empty].reset_index(drop=True)


def stage4_smooth_and_filter(blankspot2, iterations, min_area_m2):
    smoothed = smooth_geodataframe(blankspot2, iterations=iterations)
    smoothed["luas_m2"] = smoothed.geometry.area
    kept = smoothed[smoothed["luas_m2"] >= min_area_m2].reset_index(drop=True)
    return smoothed, kept


def stage5_identity(blankspot3, aoi):
    result = gpd.overlay(blankspot3, aoi, how="identity", keep_geom_type=True)
    result = result[~result.geometry.is_empty].reset_index(drop=True)
    result["luas_m2"] = result.geometry.area  # hitung ulang setelah terpotong batas AOI
    return result


# ------------------------------------------------------------
# ORCHESTRATOR (dengan log detail)
# ------------------------------------------------------------
def run_pipeline(
    aoi_path, point_path, cfg: BlankspotConfig,
    infra_path=None, aoi_layer=None, point_layer=None, infra_layer=None,
    progress_cb=None,
):
    t0 = time.time()

    def emit(msg):
        if progress_cb:
            progress_cb(f"[{time.time() - t0:6.1f}s] {msg}")

    use_infra = bool(infra_path)
    if cfg.distance_trees_m <= GROW_REDUCTION_M * 2:
        raise ValueError("Distance Trees terlalu kecil (harus > 0.6 m).")

    emit("=== PARAMETER ===")
    emit(f"Distance Trees           : {cfg.distance_trees_m:g} m")
    emit(f"  -> buffer tree point   : {cfg.buffer_point_m:g} m (1/2 Distance Trees)")
    emit(f"  -> shrink              : -{cfg.shrink_m:g} m (= buffer tree point)")
    emit(f"  -> grow                : +{cfg.grow_m:g} m (buffer - {GROW_REDUCTION_M:g} m)")
    emit(f"Smoothing iterations     : {cfg.smooth_iterations} (default)")
    emit(f"Minimum Area Detected    : {cfg.min_area_m2:g} m2")
    emit(f"Infrastructure buffer    : {f'{cfg.infra_buffer_m:g} m (polygon di-buffer lalu di-erase dari AOI)' if use_infra else 'tidak dipakai (layer kosong)'}")

    emit("=== MEMBACA DATA ===")
    aoi = load_layer(aoi_path, aoi_layer)
    emit(f"AOI Polygon  : {len(aoi)} fitur | {_check_geom(aoi, 'Polygon', 'AOI Polygon')} | CRS {aoi.crs}")
    point = load_layer(point_path, point_layer)
    emit(f"Tree Point   : {len(point)} fitur | {_check_geom(point, 'Point', 'Tree Point')} | CRS {point.crs}")
    infra = None
    if use_infra:
        infra = load_layer(infra_path, infra_layer)
        emit(f"Infrastructure: {len(infra)} fitur | {_check_geom(infra, 'Polygon', 'Infrastructure buffer')} | CRS {infra.crs}")

    original_crs = aoi.crs
    aoi = ensure_projected(aoi)
    if str(aoi.crs) != str(original_crs):
        emit(f"CRS geografis terdeteksi -> bekerja sementara di {aoi.crs.to_string()} (meter)")
    point = point.to_crs(aoi.crs)
    if infra is not None:
        infra = infra.to_crs(aoi.crs)
    emit(f"Luas AOI: {_area_ha(aoi):,.2f} ha")

    # STAGE 1
    emit("=== STAGE 1: Erase infrastruktur dari AOI ===")
    if infra is not None:
        aoi_erased = stage1_erase_infrastructure(aoi, infra, cfg.infra_buffer_m)
        emit(f"{len(infra)} polygon infrastruktur ({_area_ha(infra):,.2f} ha) di-buffer "
             f"{cfg.infra_buffer_m:g} m lalu di-erase -> luas AOI tersisa {_area_ha(aoi_erased):,.2f} ha")
    else:
        aoi_erased = gpd.GeoDataFrame(geometry=[unary_union(aoi.geometry)], crs=aoi.crs)
        emit("Dilewati (Infrastructure buffer tidak diisi) — AOI dipakai utuh")

    # STAGE 2
    emit("=== STAGE 2: Erase buffer tree point ===")
    blankspot1 = stage2_erase_points(aoi_erased, point, cfg.buffer_point_m)
    emit(f"Buffer {cfg.buffer_point_m:g} m pada {len(point)} titik -> blankspot1 "
         f"{_area_ha(blankspot1):,.2f} ha")

    # STAGE 3
    emit("=== STAGE 3: Shrink - grow - explode ===")
    blankspot2 = stage3_shrink_grow_explode(blankspot1, cfg.shrink_m, cfg.grow_m)
    emit(f"Shrink -{cfg.shrink_m:g} m lalu grow +{cfg.grow_m:g} m -> {len(blankspot2)} polygon "
         f"(single part), {_area_ha(blankspot2):,.2f} ha")
    if blankspot2.empty:
        emit("Tidak ada areal kosong tersisa setelah shrink. Selesai tanpa hasil.")
        return gpd.GeoDataFrame(columns=["luas_m2", "geometry"], geometry="geometry",
                                crs=original_crs)

    # STAGE 4
    emit("=== STAGE 4: Smoothing & filter luas minimum ===")
    smoothed, blankspot3 = stage4_smooth_and_filter(blankspot2, cfg.smooth_iterations, cfg.min_area_m2)
    emit(f"Smoothing selesai ({cfg.smooth_iterations} iterasi): {len(smoothed)} polygon")
    emit(f"Filter luas >= {cfg.min_area_m2:g} m2: {len(blankspot3)} lolos, "
         f"{len(smoothed) - len(blankspot3)} dibuang")
    if blankspot3.empty:
        emit("Tidak ada polygon yang memenuhi Minimum Area Detected.")
        return gpd.GeoDataFrame(columns=["luas_m2", "geometry"], geometry="geometry",
                                crs=original_crs)
    emit(f"Luas polygon: min {blankspot3.luas_m2.min():,.1f} | rata-rata "
         f"{blankspot3.luas_m2.mean():,.1f} | maks {blankspot3.luas_m2.max():,.1f} m2")

    # STAGE 5
    emit("=== STAGE 5: Identity dengan AOI ===")
    final = stage5_identity(blankspot3, aoi)
    emit(f"Identity selesai: {len(final)} polygon, atribut AOI ikut terbawa "
         f"({len([c for c in final.columns if c not in ('geometry', 'luas_m2')])} field)")

    total_ha = _area_ha(final)
    final = final.to_crs(original_crs)
    emit(f"=== SELESAI === {len(final)} polygon blankspot | total {total_ha:,.2f} ha | "
         f"waktu {time.time() - t0:.1f} s")
    return final
