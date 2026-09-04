# -*- coding: utf-8 -*-
"""
Smoothing poligon tanpa arcpy, menggunakan algoritma Chaikin (corner-cutting).
Efeknya mirip SmoothPolygon algoritma PAEK: sudut tajam dihaluskan tanpa
memindahkan vertex terlalu jauh dari bentuk asli.
"""

import numpy as np
from shapely.geometry import Polygon, MultiPolygon


def _chaikin_ring(coords, iterations):
    coords = np.array(coords, dtype=float)
    is_closed = np.allclose(coords[0], coords[-1])
    if is_closed:
        coords = coords[:-1]

    for _ in range(iterations):
        new_coords = []
        n = len(coords)
        if n < 3:
            break
        for i in range(n):
            p0 = coords[i]
            p1 = coords[(i + 1) % n]
            q = 0.75 * p0 + 0.25 * p1
            r = 0.25 * p0 + 0.75 * p1
            new_coords.append(q)
            new_coords.append(r)
        coords = np.array(new_coords)

    if is_closed:
        coords = np.vstack([coords, coords[0]])
    return coords.tolist()


def chaikin_smooth_polygon(geom, iterations=2):
    """Smoothing satu geometry (Polygon/MultiPolygon). Geometry lain dikembalikan apa adanya."""
    if geom is None or geom.is_empty:
        return geom

    if geom.geom_type == "MultiPolygon":
        return MultiPolygon([chaikin_smooth_polygon(g, iterations) for g in geom.geoms])

    if geom.geom_type != "Polygon":
        return geom

    exterior = _chaikin_ring(list(geom.exterior.coords), iterations)
    interiors = [_chaikin_ring(list(ring.coords), iterations) for ring in geom.interiors]

    try:
        smoothed = Polygon(exterior, interiors)
        if not smoothed.is_valid:
            smoothed = smoothed.buffer(0)
        return smoothed
    except Exception:
        return geom  # fallback: kalau smoothing gagal, pakai geometry asli


def smooth_geodataframe(gdf, iterations=2):
    """Terapkan smoothing ke semua geometry dalam sebuah GeoDataFrame."""
    gdf = gdf.copy()
    gdf["geometry"] = gdf.geometry.apply(lambda g: chaikin_smooth_polygon(g, iterations))
    gdf["geometry"] = gdf.geometry.buffer(0)  # perbaiki self-intersection kecil pasca-smoothing
    gdf = gdf[~gdf.geometry.is_empty].reset_index(drop=True)
    return gdf
