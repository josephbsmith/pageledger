#!/usr/bin/env python3
import tempfile
from pathlib import Path

from pageledger import capture, diff


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    page = root / "policy.html"
    ledger = root / "ledger"
    page.write_text("<h1>Policy</h1><p>Fee is $10.</p>", encoding="utf-8")
    first = capture(str(page), ledger)
    page.write_text("<h1>Policy</h1><p>Fee is $12.</p><p>Effective today.</p>", encoding="utf-8")
    second = capture(str(page), ledger)
    report = diff(ledger)
    assert first["sha256"] != second["sha256"]
    assert report["document_changed"] is True
    assert report["changes"] == [
        {"kind": "replace", "before": ["Fee is $10."], "after": ["Fee is $12.", "Effective today."]}
    ]
    assert (ledger / first["snapshot"]).exists()

    # Edge case: empty HTML file
    empty = root / "empty.html"
    empty.write_text("", encoding="utf-8")
    empty_ledger = root / "empty_ledger"
    empty_result = capture(str(empty), empty_ledger)
    assert len(empty_result["passages"]) == 0, "empty HTML should extract 0 passages"
    assert empty_result["sha256"] is not None, "empty document should still have sha256"

    # Edge case: invalid UTF-8 bytes (malformed; stdlib handles with errors="replace")
    invalid = root / "invalid.html"
    invalid.write_bytes(b"<p>Valid start</p>\xff\xfe<p>After invalid</p>")
    invalid_ledger = root / "invalid_ledger"
    invalid_result = capture(str(invalid), invalid_ledger)
    assert invalid_result["sha256"] is not None, "malformed document should capture sha256"
    assert len(invalid_result["passages"]) >= 1, "malformed HTML should extract passages with fallback"

print("PageLedger check passed")
