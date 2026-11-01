import csv
import io

from app.core.export_security import csv_bytes, csv_safe


def test_csv_safe_neutralizes_spreadsheet_formula_prefixes():
    payloads = ["=HYPERLINK(\"https://example.invalid\")", "+cmd|'/C calc'!A0",
                "@SUM(1,1)", "\t=1+1", "\r=1+1"]
    for payload in payloads:
        assert csv_safe(payload) == "'" + payload


def test_csv_bytes_quotes_and_preserves_embedded_newlines_and_quotes():
    content = csv_bytes([["line one\nline two", 'say "hello"']], ["note", "value"])
    rows = list(csv.reader(io.StringIO(content.decode("utf-8"), newline="")))
    assert rows == [["note", "value"], ["line one\nline two", 'say "hello"']]
    assert content.startswith(b'"note","value"')
