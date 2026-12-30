# OfferCheck
Investigate before you trust.

## Local development

From the OfferCheck root, run:

    .venv/bin/python -I -B backend/dev.py

Open http://127.0.0.1:8000/ and select **Load sample**. Development mode
needs no credentials and rejects live investigations. Uvicorn watches existing
Python files under backend and restarts the worker when you save changes.
Reloading discards in-memory state and may interrupt a scan. Refresh the
browser to pick up HTML, CSS or JavaScript changes. Stop with Ctrl+C.
Use the separate non-reloading server below for explicitly authorized live use.

## Milestone 4 · Offer investigation workspace

From OfferCheck, start the synthetic dashboard with the existing project environment:

    cd backend
    ../.venv/bin/python -E -s -B -m offercheck.api

Open http://127.0.0.1:8000/ using that exact host. Choose **Load sample** and
**Run investigation** after checking the extracted details. The fictional Microsoft sample should return 65 heuristic
points. Check the timeline and activity log, sender warning, payment request,
unresolved checks and evidence rows. Use **Edit details** to change the sender
to microsoft.com and remove the fee request. **New case** clears the form.
Demo uses fixtures, so no source links are offered. Check at narrow phone widths too.

Live mode is optional. Only with confirmed free-credit-only billing, start the
server with the additional flag `--live-free-credits` instead. Choose Live mode,
review the exact public terms, then cancel or confirm one run. Do not retry an
interrupted live submission. Evidence links open third-party sites only when
clicked. Review their domains first. The email and screenshots are processed by
the local FastAPI server, never forwarded to providers. Only approve public
company and job information. Sender, reference and location stay local.
New employers can have ambiguous or unresolved domains. Demo mode has
Microsoft fixtures only, so use it for local checks without network calls.
No browser storage, remote assets or frontend package installation is needed.

### Optional screenshot input on macOS

Drop or paste a single upright PNG/JPEG up to 5 MiB, 16 megapixels and
8192 pixels per dimension. The helper reads stdin and returns text to
localhost. Verify OCR manually. If recognition fails, paste the text or
use manual entry. No cloud OCR fallback exists.

Run the synthetic check from backend with the helper already built:

    ../.venv/bin/python -E -s -B vision_check.py

The native helper is a local build artifact in .venv. On another Mac with
existing Apple command-line tools, build it from backend only if absent:

    TMPDIR="$PWD/../.venv" /usr/bin/clang -fobjc-arc -framework Foundation -framework Vision -framework ImageIO -framework CoreGraphics -framework CoreVideo vision.m -o ../.venv/offercheck-vision

### Offline checks

Offline tests from backend (Node is optional for JavaScript tests):

    ../.venv/bin/python -I -B offline.py
    ../.venv/bin/python -E -s -B -m tests.test_dashboard | node ../frontend/dashboard.test.mjs

The JS harness uses a synthetic stream and a minimal DOM stand-in. It does
not verify browser layout.
See [backend instructions](backend/README.md) for setup and verification.

## Milestone 1 local environment

Tested with Python 3.13.5. From OfferCheck, create the environment once
with `python3 -I -S -m venv --without-pip .venv`. No packages are required.

Run offline tests from OfferCheck:

    cd backend
    ../.venv/bin/python -E -s -B -m unittest discover -s tests -v

## Milestone 1 live probe (already completed, do not repeat)

Only run in a trusted environment with outbound DNS and HTTPS access,
a backend PRODUCK_API_KEY already supplied securely, and confirmed
hackathon-only credits with no monetary overages. The flag acknowledges
that prerequisite. It cannot enforce account billing settings.

From backend:

    ../.venv/bin/python -E -s -B -m offercheck.probe --live-free-credits

The client uses the supplied [Produck Quickstart](https://agentic.tryproduck.com/quickstart)
endpoint over Streamable HTTP. It initializes MCP, calls search for each
approved route and uses execute only on a matching route and access mode.
It queries Microsoft Corporation in Washington and searches for software
engineering roles on Microsoft careers domains. Search hits alone cannot
establish that a job is open or a recruiter is authentic.

An exclusive .attempt-<provider> marker reserves each execution before
submission. Preserve markers even after timeouts. They apply only to this
checkout. No retry, redirect, raw response logging or credential file loading.
The client supports sequential JSON and SSE replies, not resumable sessions.
It assumes Produck's text envelope and route schemas from earlier discovery.

The developer subsequently confirmed HTTP 200 for GLEIF and Exa manually.
Offline fixtures test control flow only.
