# -*- coding: utf-8 -*-
"""
Blankspot Areal Identification - Kebun Sawit (versi open-source, tanpa arcpy)
==============================================================================
Logika identik dengan versi arcpy: 5 stage berurutan.
Mendukung input Shapefile (.shp) dan File Geodatabase (.gdb, read-only,
lewat driver OpenFileGDB bawaan GDAL/fiona).

    1. buffer jalan/sungai -> erase dari AOI            -> aoi_erased
    2. buffer titik sawit  -> erase dari aoi_erased      -> blankspot1
    3. shrink (-) -> grow (+) -> explode multipart       -> blankspot2
    4. smoothing (Chaikin) -> hitung luas -> filter luas -> blankspot3
    5. identity dengan AOI                                 -> blankspot_final
"""

from dataclasses import dataclass

import geopandas as gpd
from shapely.ops import unary_union

from .smoothing import smooth_geodataframe


@dataclass
class BlankspotConfig:
    buffer_line_m: float = 3.0
    buffer_point_m: float = 5.0
    shrink_m: float = 5.0
    grow_m: float = 4.8
    smooth_iterations: int = 2
    min_area_m2: float = 50.0


# ------------------------------------------------------------
# I/O helpers
# ------------------------------------------------------------
def load_layer(path, layer=None):
    """Baca shapefile (.shp) atau layer dari File Geodatabase (.gdb)."""
    if layer:
        return gpd.read_file(path, layer=layer)
    return gpd.read_file(path)


def ensure_projected(gdf):
    """Kalau CRS masih geografis (derajat), reproject otomatis ke UTM
    terdekat supaya semua jarak buffer dalam meter valid."""
    if gdf.crs is None:
        raise ValueError("Layer tidak memiliki CRS terdefinisi — cek data sumber.")
    if gdf.crs.is_geographic:
        utm_crs = gdf.estimate_utm_crs()
        return gdf.to_crs(utm_crs)
    return gdf


def save_output(gdf, out_path, brand="Fawaid Corp."):
    """Simpan hasil sebagai GeoPackage (default) atau Shapefile.
    Menambahkan field 'created_by' sebagai watermark branding pada data."""
    gdf = gdf.copy()
    gdf["created_by"] = brand

    if out_path.lower().endswith(".shp"):
        gdf.to_file(out_path, driver="ESRI Shapefile")
        return out_path
    if not out_path.lower().endswith(".gpkg"):
        out_path += ".gpkg"
    gdf.to_file(out_path, driver="GPKG")
    return out_path


# ------------------------------------------------------------
# STAGE 1 - Buffer jalan/sungai, erase dari AOI -> aoi_erased
# ------------------------------------------------------------
def stage1_erase_road_river(aoi, line, cfg: BlankspotConfig):
    line_buf = unary_union(line.buffer(cfg.buffer_line_m))
    aoi_geom = unary_union(aoi.geometry)
    erased = aoi_geom.difference(line_buf)
    return gpd.GeoDataFrame(geometry=[erased], crs=aoi.crs)


# ------------------------------------------------------------
# STAGE 2 - Buffer titik sawit, erase dari aoi_erased -> blankspot1
# ------------------------------------------------------------
def stage2_erase_points(aoi_erased, point, cfg: BlankspotConfig):
    pt_buf = unary_union(point.buffer(cfg.buffer_point_m))
    erased = unary_union(aoi_erased.geometry).difference(pt_buf)
    return gpd.GeoDataFrame(geometry=[erased], crs=aoi_erased.crs)


# ------------------------------------------------------------
# STAGE 3 - Shrink -> grow -> explode multipart -> blankspot2
# ------------------------------------------------------------
def stage3_shrink_grow_explode(blankspot1, cfg: BlankspotConfig):
    shrink_val = -abs(cfg.shrink_m)  # pastikan selalu negatif (shrink)

    shrunk = unary_union(blankspot1.geometry).buffer(shrink_val)
    grown = shrunk.buffer(cfg.grow_m)

    gdf = gpd.GeoDataFrame(geometry=[grown], crs=blankspot1.crs)
    exploded = gdf.explode(index_parts=False).reset_index(drop=True)
    exploded = exploded[~exploded.geometry.is_empty].reset_index(drop=True)
    return exploded


# ------------------------------------------------------------
# STAGE 4 - Smoothing + hitung luas + filter luas minimal -> blankspot3
# ------------------------------------------------------------
def stage4_smooth_and_filter(blankspot2, cfg: BlankspotConfig):
    smoothed = smooth_geodataframe(blankspot2, iterations=cfg.smooth_iterations)
    smoothed["luas_m2"] = smoothed.geometry.area
    filtered = smoothed[smoothed["luas_m2"] >= cfg.min_area_m2].reset_index(drop=True)
    return filtered


# ------------------------------------------------------------
# STAGE 5 - Identity dengan AOI -> blankspot_final
# ------------------------------------------------------------
def stage5_identity(blankspot3, aoi):
    return gpd.overlay(blankspot3, aoi, how="identity", keep_geom_type=True)


# ------------------------------------------------------------
# ORCHESTRATOR
# ------------------------------------------------------------
def run_pipeline(
    aoi_path, point_path, line_path, cfg: BlankspotConfig,
    aoi_layer=None, point_layer=None, line_layer=None,
    progress_cb=None,
):
    def emit(msg):
        if progress_cb:
            progress_cb(msg)

    emit("Membaca data input ...")
    aoi = load_layer(aoi_path, aoi_layer)
    point = load_layer(point_path, point_layer)
    line = load_layer(line_path, line_layer)

    original_crs = aoi.crs
    aoi = ensure_projected(aoi)
    point = point.to_crs(aoi.crs)
    line = line.to_crs(aoi.crs)

    emit("STAGE 1: Erase jalan/sungai dari AOI ...")
    aoi_erased = stage1_erase_road_river(aoi, line, cfg)

    emit("STAGE 2: Erase titik sawit dari AOI ...")
    blankspot1 = stage2_erase_points(aoi_erased, point, cfg)

    emit("STAGE 3: Shrink - grow - explode multipart ...")
    blankspot2 = stage3_shrink_grow_explode(blankspot1, cfg)

    emit("STAGE 4: Smoothing & filter luas minimal ...")
    blankspot3 = stage4_smooth_and_filter(blankspot2, cfg)

    emit("STAGE 5: Identity dengan AOI ...")
    blankspot_final = stage5_identity(blankspot3, aoi)

    blankspot_final = blankspot_final.to_crs(original_crs)
    emit(f"Selesai. Total {len(blankspot_final)} poligon blankspot.")
    return blankspot_final
