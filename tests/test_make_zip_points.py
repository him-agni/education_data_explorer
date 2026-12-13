"""Unit tests for scripts/make_zip_points.py (no warehouse, no download)."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import make_zip_points as mzp  # noqa: E402

HEADER = "GEOID\tALAND\tAWATER\tALAND_SQMI\tAWATER_SQMI\tINTPTLAT\tINTPTLONG                    \n"


def test_points_for_the_wanted_zip_areas_only():
    lines = [HEADER, "20814\t1\t2\t3\t4\t38.9912345\t-77.0987654   \n", "90210\t1\t2\t3\t4\t34.1\t-118.4\n"]
    assert mzp.zip_points(lines, {"20814"}) == {"20814": [38.99123, -77.09877]}


def test_a_missing_zip_area_is_an_error():
    with pytest.raises(mzp.GazetteerError, match="1 ZIP areas are not in the file"):
        mzp.zip_points([HEADER, "20814\t1\t2\t3\t4\t38.9\t-77.1\n"], {"20814", "24061"})


def test_a_file_without_internal_points_is_refused():
    with pytest.raises(mzp.GazetteerError, match="missing column"):
        mzp.zip_points(["GEOID\tALAND\n", "20814\t1\n"], {"20814"})
