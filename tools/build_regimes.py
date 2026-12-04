#!/usr/bin/env python3
"""Build static/regimes.json: what the four Euro-Atlantic weather regimes look
like and what they do to the weather, for the crystal ball's small maps.

The regimes are defined the way ECMWF does for its extended range (Forecast
User Guide 8.2.2, Ferranti et al. 2015): daily 500 hPa height anomalies over
80W-40E, 30-90N, reduced to ten EOFs, sorted by k-means into four clusters over the cold half of
the year (October to April), when they are strongest. Every day of the year then
belongs to the regime its own pattern resembles most, if it resembles one at all
(correlation of at least CLEAR): "blocking" is the same thing in August as in
January. Clustering the summer by itself gives four other patterns, which the
names do not fit.

Each regime then has, as the mean of its days: the sea-level pressure (the
isobars), the temperature against normal, and the rain against normal.

Data: NCEP/NCAR Reanalysis 1, 1991-2020, NOAA PSL (public domain), about
110 MB, cut to the area by their server. Needs numpy and scipy; neither the
site nor its tests do:

    python tools/build_regimes.py DOWNLOAD_DIR [--check]
"""

import json
import sys
import time
import urllib.request
from itertools import permutations
from pathlib import Path

import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.io import netcdf_file
from scipy.ndimage import uniform_filter1d

YEARS = range(1991, 2021)
BASE = "https://psl.noaa.gov/thredds/ncss/grid/Datasets/ncep.reanalysis.dailyavgs"
FILES = {
    "z": ("pressure/hgt.{y}.nc", "hgt", "north=90&south=30&west=-80&east=40&vertCoord=500&horizStride=2"),
    "p": ("surface/slp.{y}.nc", "slp", "north=75&south=30&west=-65&east=50"),
    "t": ("surface/air.sig995.{y}.nc", "air", "north=75&south=30&west=-65&east=50"),
    "r": ("surface_gauss/prate.sfc.gauss.{y}.nc", "prate", "north=75&south=30&west=-65&east=50&horizStride=2"),
}
SEASONS = {"cold": (10, 11, 12, 1, 2, 3, 4), "warm": (5, 6, 7, 8, 9)}
REGIMES = ("nao_plus", "nao_minus", "blocking", "atlantic_ridge")
#: Where each regime has its high (+) and its low (-), to name the clusters.
MARKS = {
    "nao_plus": {(65, -35): -1, (40, -20): 1},
    "nao_minus": {(65, -35): 1, (40, -20): -1},
    "blocking": {(60, 15): 1, (60, -40): -1},
    "atlantic_ridge": {(55, -30): 1, (60, 20): -1},
}
EOFS = 10
CLEAR = 0.5
OUT = Path(__file__).resolve().parent.parent / "static" / "regimes.json"


def fetch(folder: Path) -> None:
    for year in YEARS:
        for key, (path, var, box) in FILES.items():
            target = folder / f"{key}{year}.nc"
            if target.exists():
                continue
            url = f"{BASE}/{path.format(y=year)}?var={var}&{box}&time_start={year}-01-01T00:00:00Z&time_end={year}-12-31T00:00:00Z&accept=netcdf3"
            with urllib.request.urlopen(url, timeout=120) as response:
                target.write_bytes(response.read())
            time.sleep(0.3)


def load(folder: Path, key: str):
    """(days, lat, lon) without 29 February, north first, with its axes."""
    parts = []
    for year in YEARS:
        with netcdf_file(str(folder / f"{key}{year}.nc"), mmap=False) as f:
            values = f.variables[FILES[key][1]].data.astype(np.float32).squeeze()
            lat, lon = f.variables["lat"].data.copy(), f.variables["lon"].data.copy()
        if len(values) == 366:
            values = np.delete(values, 59, axis=0)
        assert len(values) == 365 and np.nanmax(np.abs(values)) < 1e7, (key, year)
        if np.isnan(values).any():
            # 2014's rain has gaps on most days at the source: that year is left out.
            print(f"{key} {year}: gaps, left out")
            values[:] = np.nan
        parts.append(values)
    return np.concatenate(parts), lat, np.where(lon > 180, lon - 360, lon)


def anomalies(values):
    """Against the smoothed normal of each calendar day."""
    by_day = np.nanmean(values.reshape(len(YEARS), 365, *values.shape[1:]), axis=0)
    normal = uniform_filter1d(by_day, 31, axis=0, mode="wrap")
    return values - np.tile(normal, (len(YEARS), 1, 1)), normal


def kmeans(points, k, tries=60, seed=1):
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(tries):
        centres = points[rng.choice(len(points), k, replace=False)]
        for _ in range(200):
            label = ((points[:, None] - centres) ** 2).sum(axis=2).argmin(axis=1)
            new = np.array([points[label == i].mean(axis=0) if (label == i).any() else centres[i] for i in range(k)])
            if np.allclose(new, centres):
                break
            centres = new
        cost = ((points - centres[label]) ** 2).sum()
        if best is None or cost < best[0]:
            best = (cost, label, centres)
    return best[1], best[2]


def name_clusters(maps, lat, lon):
    """Cluster index -> regime, the assignment that fits the marks best."""
    def fit(field, regime):
        at = lambda la, lo: field[np.abs(lat - la).argmin(), np.abs(lon - lo).argmin()]  # noqa: E731
        return sum(sign * at(*where) for where, sign in MARKS[regime].items())

    return max(permutations(REGIMES), key=lambda order: sum(fit(m, r) for m, r in zip(maps, order)))


def build(folder: Path, check: bool):
    z, zlat, zlon = load(folder, "z")
    p, lat, lon = load(folder, "p")
    t, _, _ = load(folder, "t")
    r, rlat, rlon = load(folder, "r")
    za, _ = anomalies(z)
    pa, pn = anomalies(p / 100)
    ta, _ = anomalies(t)
    r = np.maximum(r, 0)
    _, rn = anomalies(r)
    month = np.tile(np.repeat(range(1, 13), (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)), len(YEARS))
    doy = np.tile(np.arange(365), len(YEARS))
    weight = np.sqrt(np.maximum(np.cos(np.radians(zlat)), 0))[:, None]
    smooth = uniform_filter1d(za, 5, axis=0)  # a regime lasts days, a passing low does not
    out = {"lat": [float(lat[0]), float(lat[-1])], "lon": [float(lon[0]), float(lon[-1])], "ny": len(lat), "nx": len(lon),
           "years": [YEARS[0], YEARS[-1]], "seasons": {}}
    flat = (smooth * weight).reshape(len(smooth), -1)
    cold = np.isin(month, SEASONS["cold"])
    x = flat[cold]
    u, s, _vt = np.linalg.svd(x - x.mean(axis=0), full_matrices=False)
    label, _ = kmeans(u[:, :EOFS] * s[:EOFS], 4)
    order = name_clusters([za[cold][label == i].mean(axis=0) for i in range(4)], zlat, zlon)
    centres = np.array([x[label == i].mean(axis=0) for i in range(4)])
    unit = lambda m: (m - m.mean(axis=1, keepdims=True)) / np.linalg.norm(m - m.mean(axis=1, keepdims=True), axis=1, keepdims=True)  # noqa: E731
    match = unit(flat) @ unit(centres).T  # each day's correlation with each regime
    if check:
        print(f"{EOFS} EOFs explain {(s[:EOFS] ** 2).sum() / (s ** 2).sum():.0%} of the cold season")
    for season, months in SEASONS.items():
        mine = np.isin(month, months)
        season_normal = np.mean([pn[d] for d in range(365) if month[d] in months], axis=0)
        block = {}
        for i, regime in enumerate(order):
            days = np.where(mine & (match.argmax(axis=1) == i) & (match[:, i] >= CLEAR))[0]
            # Rain as the sum over the days against what those calendar days bring.
            ratio = np.nanmean(r[days], axis=0) / np.maximum(rn[doy[days]].mean(axis=0), 1e-7)
            on = RegularGridInterpolator((rlat[::-1], rlon), ratio[::-1], bounds_error=False, fill_value=None)
            rain = on(np.stack(np.meshgrid(lat, lon, indexing="ij"), axis=-1))
            block[regime] = {
                "share": round(len(days) / int(mine.sum()), 2),
                "p": np.rint((season_normal + pa[days].mean(axis=0)) * 10 - 10000).astype(int).ravel().tolist(),  # 0.1 hPa over 1000
                "t": np.rint(ta[days].mean(axis=0) * 10).astype(int).ravel().tolist(),  # 0.1 K
                "r": np.rint(rain * 100 - 100).astype(int).ravel().tolist(),  # % against normal
            }
            if check:
                at = lambda f, la, lo: f[np.abs(lat - la).argmin(), np.abs(lon - lo).argmin()]  # noqa: E731
                pf, tf, rf = pa[days].mean(axis=0), ta[days].mean(axis=0), rain
                print(f"{season:5}{regime:15} share {block[regime]['share']:.2f} days {len(days):5}  dSLP Iceland {at(pf,65,-20):+5.1f} Azores {at(pf,37.5,-25):+5.1f} Scand {at(pf,62.5,15):+5.1f} hPa | "
                      + " ".join(f"{n} {at(tf,la,lo):+.1f}K {100*at(rf,la,lo)-100:+.0f}%" for n, la, lo in (("Hamburg", 53.5, 10), ("Madrid", 40, -3.7), ("Oslo", 60, 10.7), ("Birmingham", 52.5, -2), ("Rome", 42, 12.5))))
        out["seasons"][season] = block
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(OUT, OUT.stat().st_size // 1000, "kB")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    fetch(folder)
    build(folder, "--check" in sys.argv)
