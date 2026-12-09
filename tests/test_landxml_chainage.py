"""Tests for LandXML alignment loading and station-based chainage."""

import math
from pathlib import Path

import pytest

from image_metadata_overlay.geo import chainage as cc
from image_metadata_overlay.geo import landxml

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_FILE = REPO_ROOT / "input" / "Eksport_varelager_overflate261007 (1).xml"

NTM10 = 5110

# Coordinates are "northing easting", as LandXML writes them.
# Alignment A: 50 m line north, then a quarter circle (r=20, clockwise) to
# the east, then a gap of 10 m (station jumps 10) and a 20 m irregular line.
SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
  <Alignments name="Test">
    <Alignment name="A" staStart="100" length="141.4159">
      <CoordGeom>
        <Line staStart="100" length="50">
          <Start>1244300 85700</Start><End>1244350 85700</End>
        </Line>
        <Curve rot="cw" staStart="150" length="31.4159">
          <Start>1244350 85700</Start><Center>1244350 85720</Center><End>1244370 85720</End>
        </Curve>
        <IrregularLine staStart="191.4159" length="20">
          <Start>1244370 85730</Start><End>1244370 85750</End>
          <PntList2D>1244370 85730 1244370 85740 1244370 85750</PntList2D>
        </IrregularLine>
      </CoordGeom>
    </Alignment>
    <Alignment name="Empty" staStart="0" length="0"><CoordGeom/></Alignment>
  </Alignments>
</LandXML>
"""


@pytest.fixture()
def sample(tmp_path):
    p = tmp_path / "sample.xml"
    p.write_text(SAMPLE, encoding="utf-8")
    return str(p)


def _wgs84(e, n, epsg=NTM10):
    lon, lat = cc._transformer_to_wgs84(epsg).transform(e, n)
    return lat, lon


def test_list_alignments_skips_empty(sample):
    aligns = landxml.list_alignments(sample)
    assert [a["objtype"] for a in aligns] == ["A"]
    assert aligns[0]["sta_start"] == pytest.approx(100)
    assert aligns[0]["sta_end"] == pytest.approx(211.4159, abs=1e-3)


def test_load_requires_epsg_when_file_has_none(sample):
    with pytest.raises(ValueError, match="EPSG"):
        landxml.load_alignment(sample, 0)


def test_coordinates_are_easting_northing(sample):
    line = landxml.load_alignment(sample, 0, epsg=NTM10)
    assert line.coords_utm[0] == (85700, 1244300)
    assert line.station_start == pytest.approx(100)


def test_chainage_follows_stations(sample):
    line = landxml.load_alignment(sample, 0, epsg=NTM10)
    # 30 m up the first straight, 3 m to the east (right of a northbound line)
    lat, lon = _wgs84(85703, 1244330)
    r = cc.calculate_chainage(line, lat, lon, precision=0.01, show_offset=True)
    assert r.valid
    assert r.chainage_m == pytest.approx(130, abs=0.02)
    assert r.offset_side == "R"
    assert r.formatted.startswith("kp 0+130")


def test_curve_is_densified_and_uses_declared_length(sample):
    line = landxml.load_alignment(sample, 0, epsg=NTM10)
    # Midpoint of the arc: 45° around the centre
    a = math.radians(135)
    e = 85720 + 20 * math.cos(a)
    n = 1244350 + 20 * math.sin(a)
    r = cc.calculate_chainage(line, *_wgs84(e, n), precision=0.01)
    assert r.chainage_m == pytest.approx(150 + 31.4159 / 2, abs=0.05)


def test_gap_between_elements_interpolates_stations(sample):
    line = landxml.load_alignment(sample, 0, epsg=NTM10)
    # Middle of the 10 m gap between arc end (sta 181.4) and next start (191.4)
    r = cc.calculate_chainage(line, *_wgs84(85725, 1244370), precision=0.01)
    assert r.chainage_m == pytest.approx(186.4159, abs=0.02)
    # Inside the irregular line
    r = cc.calculate_chainage(line, *_wgs84(85740, 1244370), precision=0.01)
    assert r.chainage_m == pytest.approx(201.4159, abs=0.02)


def test_markers_land_on_round_stations(sample):
    line = landxml.load_alignment(sample, 0, epsg=NTM10)
    m = cc.get_chainage_markers_geojson(line, interval_m=25)
    stations = [f["properties"]["chainage_m"] for f in m["features"]]
    assert stations == [100, 125, 150, 175, 200]
    assert m["features"][0]["properties"]["label"] == "kp 0+100"


def test_before_start_is_na(sample):
    line = landxml.load_alignment(sample, 0, epsg=NTM10)
    r = cc.calculate_chainage(line, *_wgs84(85700, 1244290))
    assert not r.valid


def test_guess_epsg_picks_ntm_zone_near_images(sample):
    assert landxml.guess_epsg(sample)[0] is None
    lat, lon = _wgs84(85700, 1244300)
    epsg, _reason = landxml.guess_epsg(sample, lat + 0.01, lon + 0.01)
    assert epsg == NTM10


def test_guess_epsg_uses_file_crs(tmp_path):
    p = tmp_path / "crs.xml"
    p.write_text(SAMPLE.replace(
        '<Alignments name="Test">',
        '<CoordinateSystem epsgCode="5110"/><Alignments name="Test">'), encoding="utf-8")
    assert landxml.guess_epsg(str(p)) == (5110, "from file")
    assert landxml.load_alignment(str(p), 0).epsg == 5110


def test_sosi_lines_keep_zero_station_start():
    line = cc.LineGeometry(
        coords_utm=[(0, 0), (0, 100)], cumulative_dist=[0, 100], total_length=100,
        epsg=25832, object_id=1, object_type="KURVE",
    )
    assert line.station_start == 0
    feats = cc.get_chainage_markers_geojson(line, interval_m=50)["features"]
    assert [f["properties"]["chainage_m"] for f in feats] == [0, 50, 100]


def test_real_quadri_export():
    if not REAL_FILE.exists():
        pytest.skip("LandXML sample export not present")
    aligns = landxml.list_alignments(str(REAL_FILE))
    centre = next(a for a in aligns if a["objtype"].endswith("Centre Line"))
    line = landxml.load_alignment(str(REAL_FILE), centre["id"], epsg=NTM10)
    assert line.station_start == pytest.approx(157.250151)
    assert line.total_length == pytest.approx(72.585485, abs=1e-3)
    # Vertex written as staStart="194.688429" (N 1244314.192233, E 85670.119653)
    r = cc.calculate_chainage(line, *_wgs84(85670.119653, 1244314.192233), precision=0.001)
    assert r.chainage_m == pytest.approx(194.688, abs=0.002)
