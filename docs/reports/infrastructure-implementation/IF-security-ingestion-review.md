# Security review: form-capture ingestion (phone → ODK Central → Opsyn)

Date: 23 November 2026. Scope: every path by which data captured on a phone reaches Opsyn. That
covers submission XML, attachment bytes, attachment names, the content types Central reports,
OData discovery pages, the submission metadata returned by Central's REST API, and what Opsyn
later shows, serves or forwards to reviewers.

Method: a red-team suite
(`backend/tests/unit/test_field_collection_ingestion_attacks.py`) run against the code **before**
any fix, then the fixes, then the suite again.
- The attacks are inert byte patterns (the magic numbers and markers of each malware family);
  no live malware was used.
- Everything ran in disposable containers and databases.
- Evidence is in `evidence/IF-security-ingestion/`, starting with `attacks-before-fix.txt`.

## Threat model

The attacker is a collector, or anyone holding a setup code or a stolen phone. They fully control:
- the submission XML;
- every attachment's bytes, filename and content type;
- the text and number values;
- the GPS string.

A compromised or impersonated Central could also control the API responses. The targets:
- reviewers, who download or view evidence;
- the Opsyn server (parsing, memory, the database);
- other tenants and assignments.

## Findings

| # | Attack | Before | Now | Fix |
|---|---|---|---|---|
| 1 | **Malware disguised as the photo**: Windows `.exe`, Linux ELF, shell script, HTML/SVG with script, APK/ZIP, Office macro (OLE), PDF with JavaScript, Windows `.lnk` | **OPEN**: accepted, forwarded to deployment evidence, downloadable | blocked | Photo fields accept only JPEG/PNG **by their bytes**; anything else becomes the receipt issue `unsafe_media_content:<field>`, which blocks forwarding |
| 2 | **The same malware in the free file field** | **OPEN** | blocked | File fields accept only JPEG, PNG, text-only PDF and plain UTF-8 text. Executables, scripts, archives, macro documents, markup and PDFs with `/JavaScript`, `/Launch`, `/OpenAction`, `/EmbeddedFile` and similar are quarantined |
| 3 | **Executable or disguised filenames**: `invoice.pdf.exe`, `.scr`, `.apk`, `.bat`, `.ps1`, `.html`, `.svg`; the right-to-left override `photo‮gpj.exe` (displays as `photoexe.jpg`); zero-width and isolate characters | **OPEN**: accepted, **shown and downloaded under that name** | blocked | Such names become the issue `unsafe_media_name:<field>`. Downloads and forwarded evidence **never reuse the collector's name**: they are named `field-evidence-<sha>.<ext>` from the detected type. The UI shows invisible and bidi characters as `�` inside an isolated `<bdi>`, and its download link uses a neutral name |
| 4 | **Image decompression bombs**: a 100,000 × 100,000 PNG, a 65,000 × 65,000 JPEG (tiny files that freeze a reviewer's browser) | **OPEN** | blocked | PNG and JPEG headers are parsed without decoding; over 20,000 px per side or 50 MP is quarantined |
| 5 | **Trusting the reported content type**: Central's `Content-Type` was passed to the evidence store | **OPEN**: an attacker chose the declared type | fixed | Forwarding uses the **detected** type and a neutral name, and refuses anything the guard rejects (defence in depth) |
| 6 | Quarantined media still downloadable from the field-collection workspace | **OPEN**: served as `octet-stream` under the attacker's name | fixed | The media route answers **409 (quarantined)** for rejected bytes and serves allowed files with `nosniff`, a `default-src 'none'; sandbox` CSP and a neutral attachment name |
| 7 | XML entity bombs (billion laughs) and **XXE** (`file:///etc/passwd`) | closed | closed | Any `<!DOCTYPE` or `<!ENTITY` is refused before parsing; the receipt is kept as `invalid_xml` evidence with no values |
| 8 | 200,000-level nested XML (parser or recursion crash) | closed | closed | The 2 MB cap and the 512-node bound hold; no crash |
| 9 | Gzip bomb from Central (64 MiB that compresses to about 64 KiB) | closed | closed | The download limits apply to **decompressed** bytes |
| 10 | Path traversal in attachment names (`../../etc/passwd`, `..\`, `a/b`, NUL) | closed | closed | Central's attachment listing is refused |
| 11 | Spoofed instance IDs, revision IDs or submitters; another collector's submissions | closed | closed | Canonical `uuid:` IDs only; discovery filters by the assigned App User; forwarding re-checks the submitter against the assignment |
| 12 | SSRF through OData `@odata.nextLink` (another host, path or filter) | closed | closed | The continuation must be the same origin, path and pinned query; only an opaque `$skiptoken` is taken |
| 13 | SQL injection through values | closed | closed | Every query uses bound parameters; field keys come from the reviewed manifest |
| 14 | Stored XSS through values or labels | closed | closed | React escapes everything; there are no raw-HTML sinks; text values are not displayed |
| 15 | GPS tampering (`NaN`, `inf`, out-of-range, extra tokens, fake accuracy) | closed | closed | Strict 4-number geopoint, range-checked and accuracy-bounded; positions far from the plan need an approved variation (confirmed live) |
| 16 | Spreadsheet formula injection (`=HYPERLINK(...)`) | closed | closed | Main's exports neutralise formula prefixes (`csv_safe`); `.csv` evidence downloads as `.txt` |

Live-test findings fixed the same day:
- one mistyped reference blocked discovery (a denial of service by a single collector);
- App User names were too long for Central.

Both are in the 26C note.

## Verification

- **Red-team suite before the fix: 4 attack classes open, 5 defences holding**
  (`attacks-before-fix.txt`).
- **After the fix, every attack is blocked.** Unit **52/52**: attacks, receipts, intake, discovery,
  onboarding and Central contracts. Ruff is clean.
- **No false positives on real evidence:** both real phone photos from the live test (2.8 MB and
  1.9 MB JPEGs) are accepted and named `field-evidence-<sha>.jpg`. Test fixtures that used fake
  5-byte "photos" now use valid PNGs.
- **Frontend:**
  - typecheck clean;
  - ESLint 0 problems;
  - field-collection Vitest **64/64**, including the new disguised-name and neutral-download test;
  - build passes;
  - main's full Vitest **516/516**.
  - `ui-run1-lint/` keeps the first lint run (the regex contained control characters; rewritten
    as a code-point check).
- **DB regressions at main's head (0142).** Read-only capture of main plus 13 owned files; fresh
  clone upgraded through `if_collection_0004` to 0142. Covers onboarding, intake, inbox, discovery,
  workspace, API, bridge (forward/review), form access, delivery, issuance, collectors and schema
  compatibility.
  - Full run: **94/96 passed, 2 failed**, both stale test assumptions unrelated to the fixes:
    - a workspace test pinned readiness to `0130` with 21 tables (0142 correctly reports 24);
    - an API test looked for its work item on the first page of a paged list (the fixture holds
      more than 50).
  - Both tests now compare with the stamped revision and the tables present, and page through the
    list. Rerun on a fresh clone at 0142 (`targeted`): **2/2**.
  - Total: **96/96**.
  - Earlier attempts are kept:
    - `run1-head-0004/`: the clone was upgraded only to 0004, while main's ORM already expected
      0140's column;
    - `run2-stale-capture/`.
  - `readiness.py` (worktree) now also accepts **0140, 0141 and 0142**, each reviewed for
    field-collection impact. Main's copy still stops at `if_collection_0004`; that needs the
    copy.
- **Incident:** a failed edit emptied `tests/unit/test_field_collection_receipts.py`. It was
  restored from main's byte-identical copy (sha `808ad034…`, unchanged since 13 Nov) before
  continuing.

## Residual risk and recommendations (not fixed here)

- **Polyglots:** a valid JPEG or PNG can carry extra bytes after its image data. It is served
  only as `image/*` with `nosniff`, as an attachment and never inline, so it cannot run in Opsyn.
  Re-encoding images server-side would strip it, but needs an image library (a dependency
  decision).
- **No antivirus scan:** allowed PDFs and text are not virus-scanned. Recommended: ClamAV or the
  platform's AV on evidence storage.
- **Text-only PDFs** can still contain links. Reviewers should open them in a sandboxed viewer.
- **Central itself:** a compromised Central could serve any allowed-type content.
  Transport-level TLS and the per-profile allowlist apply; signing submissions is outside ODK.
- **Shared code:** the shared security middleware sets one CSP for every response (found in
  26C-B), so route-level CSPs are replaced. Owners of `app/core` could let stricter route CSPs
  stand.
- **Opsyn session tokens** are stored in browser storage by the main app (outside this scope).
  An XSS anywhere in Opsyn would expose them, which makes items 1–6 above important.

## Copy into main (2026-11-23 13:28:41 UTC, user-approved; restructuring session "clear")

The copy merged onto main's current files without overwriting them.
- **Already in main:** `readiness.py` equalled ours, so it was not written. The restructuring
  session had added 0140–0142 the same way.
- **Merged:** `router.py` keeps that session's own edit (runtime `None` answers 503); only our
  import and media-route guard were applied.
- **Replaced**, after checking that main had no other edits in them: `receipts.py`,
  `deployment_bridge.py`, `central.py`, `discovery_page.py`, `CollectionWorkspacePage.tsx` and its
  test, and `tests/unit/test_field_collection_receipts.py` (sha `808ad034…` base).
- **New:** `media_guard.py` and `tests/unit/test_field_collection_ingestion_attacks.py`.
- **Follow-up:** `tests/unit/test_field_collection_discovery.py`, whose old line expected the
  pre-fix refusal.
- **Interruption:** the copy script stopped (a path-join bug) after the 9 new or replaced files
  and before the router merge. A resume step verified those 9 equal the worktree and that
  `router.py` was still untouched, then merged it.
- Backups and hashes: `evidence/IF-security-ingestion/copy-into-main/`.

Post-copy checks on main:
- Ruff is clean, and `main` imports;
- field-collection unit tests **37/37**, including the attack suite;
- `tsc` and ESLint clean;
- field-collection Vitest **64/64**.

The integration tests updated in the worktree are not in main's suite.
