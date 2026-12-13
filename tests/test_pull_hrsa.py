"""Unit tests for scripts/pull_hrsa.py: the standard-library .xlsx reader."""

import io
import zipfile

import pytest

import pull_hrsa as ph
from pull_urban import PullError

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
WORKBOOK = (
    f'<workbook {NS} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
    '<sheets><sheet name="Crosswalk" sheetId="1" r:id="rId9"/></sheets></workbook>'
)
RELS = (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId9" Target="worksheets/sheet3.xml" Type="worksheet"/></Relationships>'
)
STRINGS = ["ZIP_CODE", "ZCTA", "Richmond", "PO_NAME"]
SHARED = f"<sst {NS}>" + "".join(f"<si><t>{s}</t></si>" for s in STRINGS) + "</sst>"


def workbook(rows_xml: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", WORKBOOK)
        archive.writestr("xl/_rels/workbook.xml.rels", RELS)
        archive.writestr("xl/sharedStrings.xml", SHARED)
        archive.writestr(
            "xl/worksheets/sheet3.xml", f"<worksheet {NS}><sheetData>{rows_xml}</sheetData></worksheet>"
        )
    return buffer.getvalue()


HEADER = (
    '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>3</v></c></row>'
)


@pytest.mark.parametrize("reference, number", [("A1", 0), ("C7", 2), ("Z2", 25), ("AA3", 26)])
def test_column_number(reference, number):
    assert ph.column_number(reference) == number


def test_reads_the_first_sheet_through_the_workbook_relationships():
    rows = ph.sheet_rows(
        workbook(
            HEADER + '<row r="2"><c r="A2" t="inlineStr"><is><t>23219</t></is></c><c r="B2"><v>23219</v></c>'
            '<c r="C2" t="s"><v>2</v></c></row>'
        )
    )
    assert rows == [{"ZIP_CODE": "23219", "ZCTA": "23219", "PO_NAME": "Richmond"}]


def test_missing_cells_are_none_and_empty_rows_are_skipped():
    rows = ph.sheet_rows(workbook(HEADER + '<row r="2"><c r="B2"><v>601</v></c></row><row r="3"/>'))
    assert rows == [{"ZIP_CODE": None, "ZCTA": "601", "PO_NAME": None}]


def test_a_value_outside_the_header_is_refused():
    with pytest.raises(PullError, match="outside"):
        ph.sheet_rows(workbook(HEADER + '<row r="2"><c r="E2"><v>1</v></c></row>'))


def test_in_the_job_hrsa_files_go_beside_the_urban_folder():
    args = ph.build_parser().parse_args(["--raw-root", "/Volumes/workspace/bronze/raw/urban"])
    assert str(ph.output_folder(args)).replace("\\", "/") == "/Volumes/workspace/bronze/raw/hrsa"
    assert str(ph.output_folder(ph.build_parser().parse_args([]))).replace("\\", "/") == "raw/v2/hrsa"
