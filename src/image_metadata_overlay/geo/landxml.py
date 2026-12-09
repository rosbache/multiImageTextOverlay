"""LandXML alignment loading for chainage (stationing).

Reads ``<Alignment>`` elements from a LandXML 1.x file and turns one of them
into a :class:`~image_metadata_overlay.geo.chainage.LineGeometry`, so the
alignment's own stations (profile numbers) become the image chainage.

Supported geometry elements inside ``<CoordGeom>``:

* ``Line``          – straight segment
* ``Curve``         – circular arc, densified to short chords
* ``Spiral``        – approximated by a quadratic curve through ``PI``
* ``IrregularLine`` – polyline from ``PntList2D`` (or Start/End)

LandXML writes coordinates as *northing easting*; they are stored here as
``(easting, northing)`` like the SOSI loader does.  LandXML files often carry
no coordinate system, so the EPSG code may need to come from the user (see
:func:`guess_epsg`).
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from image_metadata_overlay.geo.chainage import LineGeometry

# Max chord length (metres) when densifying curves and spirals
_DENSIFY_STEP_M = 1.0

# Coordinate systems tried by guess_epsg: ETRS89 / UTM 31-36 and NTM 5-30
_UTM_EPSGS = list(range(25831, 25837))
_NTM_EPSGS = list(range(5105, 5131))


@dataclass
class LandXMLAlignment:
    """One alignment as read from the file, stations aligned with vertices."""

    index: int                              # position in the file (used as id)
    name: str
    group: str                              # name of the parent <Alignments>
    coords: List[Tuple[float, float]]       # (easting, northing)
    stations: List[float]                   # station at each vertex
    skipped: List[str] = field(default_factory=list)  # unsupported elements

    @property
    def sta_start(self) -> float:
        return self.stations[0] if self.stations else 0.0

    @property
    def sta_end(self) -> float:
        return self.stations[-1] if self.stations else 0.0


@dataclass
class LandXMLFile:
    path: str
    epsg: Optional[int]                     # from <CoordinateSystem epsgCode>
    alignments: List[LandXMLAlignment]


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _local(tag: str) -> str:
    """Tag name without its ``{namespace}``."""
    return tag.rsplit("}", 1)[-1]


def _child(elem: ET.Element, name: str) -> Optional[ET.Element]:
    for c in elem:
        if _local(c.tag) == name:
            return c
    return None


def _floats(text: Optional[str]) -> List[float]:
    if not text:
        return []
    return [float(tok.replace(",", ".")) for tok in text.split()]


def _float_attr(elem: ET.Element, name: str) -> Optional[float]:
    v = elem.get(name)
    if v is None or v.strip() == "":
        return None
    try:
        return float(v.replace(",", "."))
    except ValueError:
        return None


def _point(elem: ET.Element, name: str) -> Optional[Tuple[float, float]]:
    """Read child *name* (``N E [Z]``) and return ``(easting, northing)``."""
    c = _child(elem, name)
    vals = _floats(c.text if c is not None else None)
    if len(vals) < 2:
        return None
    return (vals[1], vals[0])


def _arc_points(start, end, center, clockwise: bool) -> List[Tuple[float, float]]:
    """Densify a circular arc from *start* to *end* around *center*."""
    r = math.hypot(start[0] - center[0], start[1] - center[1])
    if r < 1e-9:
        return [start, end]
    a0 = math.atan2(start[1] - center[1], start[0] - center[0])
    a1 = math.atan2(end[1] - center[1], end[0] - center[0])
    # Math angles: counter-clockwise is positive
    sweep = a1 - a0
    if clockwise:
        while sweep > 0:
            sweep -= 2 * math.pi
    else:
        while sweep < 0:
            sweep += 2 * math.pi
    n = max(2, int(math.ceil(abs(sweep) * r / _DENSIFY_STEP_M)))
    pts = [
        (center[0] + r * math.cos(a0 + sweep * i / n),
         center[1] + r * math.sin(a0 + sweep * i / n))
        for i in range(n + 1)
    ]
    pts[0], pts[-1] = start, end
    return pts


def _quadratic_points(start, pi, end, length: float) -> List[Tuple[float, float]]:
    """Quadratic Bézier through tangent point *pi*: a close spiral stand-in."""
    n = max(2, int(math.ceil(length / _DENSIFY_STEP_M)))
    pts = []
    for i in range(n + 1):
        t = i / n
        a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t ** 2
        pts.append((a * start[0] + b * pi[0] + c * end[0],
                    a * start[1] + b * pi[1] + c * end[1]))
    return pts


def _element_points(geom: ET.Element) -> Optional[List[Tuple[float, float]]]:
    """Vertices of one CoordGeom element, or None when unsupported."""
    kind = _local(geom.tag)
    start = _point(geom, "Start")
    end = _point(geom, "End")

    if kind == "Line":
        if start and end:
            return [start, end]
        return None

    if kind == "Curve":
        center = _point(geom, "Center")
        if not (start and end and center):
            return [start, end] if start and end else None
        return _arc_points(start, end, center, (geom.get("rot") or "").lower() == "cw")

    if kind == "Spiral":
        if not (start and end):
            return None
        pi = _point(geom, "PI")
        if pi is None:
            return [start, end]
        length = _float_attr(geom, "length") or math.hypot(end[0] - start[0], end[1] - start[1])
        return _quadratic_points(start, pi, end, length)

    if kind == "IrregularLine":
        plist = _child(geom, "PntList2D")
        if plist is None:
            plist = _child(geom, "PntList3D")
        if plist is not None:
            vals = _floats(plist.text)
            step = 3 if _local(plist.tag) == "PntList3D" else 2
            pts = [(vals[i + 1], vals[i]) for i in range(0, len(vals) - step + 1, step)]
            if len(pts) >= 2:
                return pts
        if start and end:
            return [start, end]
        return None

    return None


def _polyline_length(pts: List[Tuple[float, float]]) -> float:
    return sum(math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
               for i in range(1, len(pts)))


def _read_alignment(elem: ET.Element, index: int, group: str) -> LandXMLAlignment:
    name = elem.get("name") or f"Alignment {index + 1}"
    align_sta = _float_attr(elem, "staStart") or 0.0

    coords: List[Tuple[float, float]] = []
    stations: List[float] = []
    skipped: List[str] = []

    coord_geom = _child(elem, "CoordGeom")
    for geom in (list(coord_geom) if coord_geom is not None else []):
        pts = _element_points(geom)
        if not pts or len(pts) < 2:
            skipped.append(_local(geom.tag))
            continue

        # Element stations: its own staStart, else continue from the last one
        sta0 = _float_attr(geom, "staStart")
        if sta0 is None:
            sta0 = stations[-1] if stations else align_sta
        geom_len = _polyline_length(pts)
        attr_len = _float_attr(geom, "length")
        # Spread the element's declared length over its vertices (corrects the
        # chord shortfall of densified curves / approximated spirals)
        scale = attr_len / geom_len if attr_len and geom_len > 1e-9 else 1.0

        acc = 0.0
        for i, p in enumerate(pts):
            if i > 0:
                acc += math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1])
            sta = sta0 + acc * scale
            if coords and math.hypot(p[0] - coords[-1][0], p[1] - coords[-1][1]) < 1e-4:
                continue  # shared vertex between consecutive elements
            coords.append(p)
            stations.append(sta)

    # Stations must not decrease along the line; fall back to plain arc length
    if any(stations[i] < stations[i - 1] - 1e-6 for i in range(1, len(stations))):
        acc = 0.0
        stations = [align_sta]
        for i in range(1, len(coords)):
            acc += math.hypot(coords[i][0] - coords[i - 1][0], coords[i][1] - coords[i - 1][1])
            stations.append(align_sta + acc)

    return LandXMLAlignment(index=index, name=name, group=group,
                            coords=coords, stations=stations, skipped=skipped)


def parse_landxml(path: str) -> LandXMLFile:
    """Parse every alignment (and the declared EPSG, if any) from *path*."""
    root = ET.parse(path).getroot()
    if _local(root.tag) != "LandXML":
        raise ValueError("Not a LandXML file (root element is not <LandXML>)")

    epsg = None
    for el in root.iter():
        if _local(el.tag) == "CoordinateSystem":
            code = el.get("epsgCode") or ""
            if code.strip().isdigit():
                epsg = int(code)
            break

    alignments: List[LandXMLAlignment] = []
    for group in root:
        if _local(group.tag) != "Alignments":
            continue
        group_name = group.get("name") or ""
        for el in group:
            if _local(el.tag) == "Alignment":
                alignments.append(_read_alignment(el, len(alignments), group_name))

    return LandXMLFile(path=path, epsg=epsg, alignments=alignments)


# ---------------------------------------------------------------------------
# Public API (mirrors the SOSI functions in geo.chainage)
# ---------------------------------------------------------------------------

def is_landxml_path(path: str) -> bool:
    return path.lower().endswith((".xml", ".landxml"))


def list_alignments(path: str) -> List[dict]:
    """Summary of every usable alignment, shaped like ``list_sosi_kurves``.

    Returns dicts ``{id, object_type, objtype, coord_count, length_m,
    sta_start, sta_end, label}``; ``id`` is the alignment's file index.
    """
    out = []
    for a in parse_landxml(path).alignments:
        if len(a.coords) < 2:
            continue
        group = f"{a.group} / " if a.group else ""
        out.append({
            "id": a.index,
            "object_type": "Alignment",
            "objtype": a.name,
            "coord_count": len(a.coords),
            "length_m": round(_polyline_length(a.coords), 1),
            "sta_start": round(a.sta_start, 3),
            "sta_end": round(a.sta_end, 3),
            "label": f"{group}{a.name} (sta {a.sta_start:.0f}–{a.sta_end:.0f})",
        })
    return out


def load_alignment(path: str, index: int, epsg: Optional[int] = None) -> LineGeometry:
    """Load alignment number *index* of *path* as a :class:`LineGeometry`.

    Chainage along the result equals the alignment's stationing.  *epsg*
    overrides the coordinate system; it is required when the file has none.
    """
    lx = parse_landxml(path)
    match = [a for a in lx.alignments if a.index == index]
    if not match:
        raise ValueError(f"Alignment {index} not found in {path!r}")
    a = match[0]
    if len(a.coords) < 2:
        raise ValueError(f"Alignment {a.name!r} has fewer than 2 points")

    epsg = epsg or lx.epsg
    if not epsg:
        raise ValueError("The LandXML file has no coordinate system; choose an EPSG code")

    s0 = a.stations[0]
    return LineGeometry(
        coords_utm=list(a.coords),
        cumulative_dist=[s - s0 for s in a.stations],
        total_length=a.stations[-1] - s0,
        epsg=int(epsg),
        object_id=a.index,
        object_type="LandXML Alignment",
        name=a.name,
        station_start=s0,
    )


def guess_epsg(
    path: str,
    near_lat: Optional[float] = None,
    near_lon: Optional[float] = None,
) -> Tuple[Optional[int], str]:
    """Best EPSG code for *path* and a short reason.

    Uses the file's ``<CoordinateSystem epsgCode>`` when present.  Otherwise,
    given a nearby WGS84 point (e.g. the centre of the images), tries ETRS89
    UTM and NTM zones and picks the one that puts the alignments closest to
    it.  Returns ``(None, reason)`` when no confident guess is possible.
    """
    lx = parse_landxml(path)
    if lx.epsg:
        return lx.epsg, "from file"

    pts = [p for a in lx.alignments for p in a.coords]
    if not pts:
        return None, "no coordinates"
    e = sum(p[0] for p in pts) / len(pts)
    n = sum(p[1] for p in pts) / len(pts)

    if 6_000_000 <= n <= 8_500_000:
        candidates, family = _UTM_EPSGS, "UTM"
    elif 900_000 <= n <= 2_700_000 and -100_000 <= e <= 400_000:
        candidates, family = _NTM_EPSGS, "NTM"
    else:
        return None, "unknown coordinate system"

    if near_lat is None or near_lon is None:
        return None, f"looks like {family}, zone unknown"

    from image_metadata_overlay.geo.chainage import _transformer_to_wgs84
    best, best_d = None, math.inf
    for code in candidates:
        try:
            lon, lat = _transformer_to_wgs84(code).transform(e, n)
        except Exception:
            continue
        d = _haversine_m(lat, lon, near_lat, near_lon)
        if d < best_d:
            best, best_d = code, d
    if best is None or best_d > 100_000:
        return None, f"looks like {family}, no zone near the images"
    return best, f"{family} zone nearest the images ({best_d / 1000:.1f} km)"


def _haversine_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(a))
