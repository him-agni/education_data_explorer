"""Unit tests for scripts/copy_volume_files.py (no workspace)."""

import argparse
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import copy_volume_files as cvf  # noqa: E402


def test_only_volume_folders_are_accepted():
    assert (
        cvf.check_volume_path("/Volumes/workspace/bronze/raw/urban/") == "/Volumes/workspace/bronze/raw/urban"
    )
    for bad in (
        "/tmp/x",
        "/Volumes/workspace/bronze",
        "/Volumes/workspace/bronze/raw/../../x",
        "/Volumes//b/c/d",
    ):
        with pytest.raises(argparse.ArgumentTypeError):
            cvf.check_volume_path(bad)


def test_plan_compares_same_size_files_and_copies_the_rest():
    source = {"a.json": 10, "b.json": 20, "c.json": 30}
    target = {"a.json": 10, "b.json": 21, "old.json": 5}
    assert cvf.plan(source, target) == (["a.json"], ["b.json", "c.json"])


def test_the_target_may_not_be_inside_the_source():
    assert cvf.main(["--source", "/Volumes/w/s/v/a", "--target", "/Volumes/w/s/v/a/b"]) == 1
