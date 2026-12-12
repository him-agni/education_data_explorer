"""Unit tests for scripts/register_download.py."""

import json

import pytest

import register_download as rd

SOURCE = "https://example.org/data/"


def write_csv(folder, name="data.csv", text='id,name\n1,"a\nb"\n2,c\n'):
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    return path


def test_csv_rows_counts_data_rows_and_quoted_line_breaks_once(tmp_path):
    assert rd.csv_rows(write_csv(tmp_path)) == 2


def test_csv_rows_rejects_an_empty_file(tmp_path):
    with pytest.raises(ValueError, match="empty"):
        rd.csv_rows(write_csv(tmp_path, text=""))


def test_entry_records_relative_path_size_rows_and_checksum(tmp_path):
    path = write_csv(tmp_path)
    entry = rd.manifest_entry(path, tmp_path, "things", "2026-12-11", "a note")
    assert entry["file"] == "data.csv"
    assert entry["rows"] == 2
    assert entry["bytes"] == path.stat().st_size
    assert entry["sha256"] == rd.sha256_file(path)
    assert entry["fetched_at"] == "2026-12-11T00:00:00+00:00"
    assert entry["downloaded_by"] == "hand, in a browser"


def test_entry_rejects_a_malformed_date(tmp_path):
    with pytest.raises(ValueError):
        rd.manifest_entry(write_csv(tmp_path), tmp_path, "things", "11/12/2026", "")


def test_register_creates_a_manifest_and_replaces_an_earlier_download():
    manifest = rd.register(None, {"dataset": "things", "sha256": "old"}, SOURCE)
    manifest = rd.register(manifest, {"dataset": "things", "sha256": "new"}, SOURCE)
    assert manifest["generated_by"] == rd.GENERATED_BY
    assert manifest["files"] == {"things": {"dataset": "things", "sha256": "new"}}


def test_register_refuses_a_manifest_from_another_source():
    manifest = rd.register(None, {"dataset": "things"}, SOURCE)
    with pytest.raises(ValueError, match="source"):
        rd.register(manifest, {"dataset": "other"}, "https://elsewhere.org/")


def test_main_writes_the_manifest_beside_the_file(tmp_path):
    path = write_csv(tmp_path)
    args = [str(path), "--dataset", "things", "--source", SOURCE, "--downloaded-on", "2026-12-11"]
    assert rd.main(args) == 0
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["files"]["things"]["rows"] == 2
    assert not (tmp_path / "manifest.json.tmp").exists()
