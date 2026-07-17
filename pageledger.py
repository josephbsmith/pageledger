#!/usr/bin/env python3
"""Immutable source capture and passage-level change reports."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


class TextExtractor(HTMLParser):
    blocks = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "tr"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.current: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1
        if tag in self.blocks and self.current:
            self.flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self.hidden:
            self.hidden -= 1
        if tag in self.blocks:
            self.flush()

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.current.append(data)

    def flush(self) -> None:
        text = re.sub(r"\s+", " ", " ".join(self.current)).strip()
        if text:
            self.parts.append(text)
        self.current = []


def acquire(target: str) -> tuple[bytes, str]:
    parsed = urllib.parse.urlparse(target)
    if parsed.scheme in {"http", "https"}:
        request = urllib.request.Request(target, headers={"User-Agent": "PageLedger/1.0"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read(), response.headers.get_content_type()
    path = Path(target)
    media = "application/pdf" if path.suffix.lower() == ".pdf" else "text/html"
    return path.read_bytes(), media


def text_from(content: bytes, media_type: str) -> tuple[list[str], str | None]:
    if media_type == "application/pdf":
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf") as temp:
                temp.write(content)
                temp.flush()
                result = subprocess.run(
                    ["pdftotext", "-layout", temp.name, "-"],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            passages = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", result.stdout)]
            return [p for p in passages if p], None
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            return [], f"PDF text extraction unavailable: {exc}"
    parser = TextExtractor()
    parser.feed(content.decode("utf-8", errors="replace"))
    parser.flush()
    return parser.parts, None


def capture(target: str, ledger_dir: str | Path) -> dict[str, Any]:
    root = Path(ledger_dir)
    root.mkdir(parents=True, exist_ok=True)
    ledger_path = root / "ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {
        "schema": "pageledger/v1",
        "target": target,
        "captures": [],
    }
    if ledger["target"] != target:
        raise ValueError(f"ledger target is {ledger['target']!r}, not {target!r}")
    content, media_type = acquire(target)
    document_hash = hashlib.sha256(content).hexdigest()
    snapshot_dir = root / "snapshots"
    snapshot_dir.mkdir(exist_ok=True)
    snapshot = snapshot_dir / f"{document_hash}.bin"
    if not snapshot.exists():
        snapshot.write_bytes(content)
    texts, warning = text_from(content, media_type)
    entry = {
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "sha256": document_hash,
        "bytes": len(content),
        "media_type": media_type,
        "snapshot": snapshot.relative_to(root).as_posix(),
        "extraction_warning": warning,
        "passages": [
            {"index": i, "sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text}
            for i, text in enumerate(texts, 1)
        ],
    }
    ledger["captures"].append(entry)
    ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    return entry


def diff(ledger_dir: str | Path, before: int = -2, after: int = -1) -> dict[str, Any]:
    ledger = json.loads((Path(ledger_dir) / "ledger.json").read_text(encoding="utf-8"))
    left, right = ledger["captures"][before], ledger["captures"][after]
    old = [p["text"] for p in left["passages"]]
    new = [p["text"] for p in right["passages"]]
    changes = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new).get_opcodes():
        if tag != "equal":
            changes.append({"kind": tag, "before": old[i1:i2], "after": new[j1:j2]})
    return {
        "target": ledger["target"],
        "before_sha256": left["sha256"],
        "after_sha256": right["sha256"],
        "document_changed": left["sha256"] != right["sha256"],
        "changes": changes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    take = commands.add_parser("capture")
    take.add_argument("target")
    take.add_argument("--ledger", required=True)
    compare = commands.add_parser("diff")
    compare.add_argument("--ledger", required=True)
    compare.add_argument("--before", type=int, default=-2)
    compare.add_argument("--after", type=int, default=-1)
    compare.add_argument("--out")
    args = parser.parse_args()
    if args.command == "capture":
        result = capture(args.target, args.ledger)
        print(f"captured {result['sha256']} with {len(result['passages'])} passages")
    else:
        result = diff(args.ledger, args.before, args.after)
        rendered = json.dumps(result, indent=2) + "\n"
        if args.out:
            Path(args.out).write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")


if __name__ == "__main__":
    main()

