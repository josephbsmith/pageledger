# PageLedger

Snapshot webpages and documents into a local evidence ledger — immutable bytes, hashed passages, diffs between any two captures.

## Run

```sh
python3 pageledger.py capture https://example.org/policy --ledger policy-ledger
python3 pageledger.py capture https://example.org/policy --ledger policy-ledger
python3 pageledger.py diff --ledger policy-ledger --out change.json
```

## Output

`capture` writes one entry per invocation to `ledger.json` (JSON array of captures with metadata, passages, and hashes) and stores source bytes immutably in `snapshots/<sha256>.bin`. Each passage is extracted and hashed independently.

`diff` emits a JSON object with `document_changed` (boolean), `before_sha256` / `after_sha256` (hex strings), and `changes` (array of operations: insert, replace, delete, or equal with before/after passage lists).

## Check

```sh
python3 test_pageledger.py
```

## The fine print

HTML extraction uses the Python standard library HTMLParser; passages are text blocks from p, li, h1-h6, blockquote, and tr elements. PDF passage extraction requires the `pdftotext` executable; the byte snapshot and document hash are still retained if extraction is unavailable. Both bytes and passages are SHA256-hashed for integrity verification. This is a local capture tool, not a crawler; it does not fetch links or follow redirects beyond the initial target request.
