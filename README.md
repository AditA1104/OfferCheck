# OfferCheck
Investigate before you trust.

OfferCheck helps applicants assess recruitment messages, internships, courses,
mentorships and funded programs. It separates textual risk from public evidence.
A real organization or published program cannot authenticate an individual offer.

## Interactive public app · Render

Deploy the [Render Blueprint](render.yaml) as a **Free Web Service** using
[these settings](DEPLOYMENT.md). One FastAPI process serves the dashboard
and analyzes arbitrary redacted opportunities on Linux. Paste text or enter
details, correct extracted fields, run the assessment, inspect flagged excerpts
and download the report. This edition uses the real deterministic rules.

**Redact before pasting.** The browser sends text to the hosted server as you
type. The app does not persist submissions. Use the local workspace for private
messages. The hosted app has no credentials, live provider access, uploads,
native Apple helpers or ledger. External claims remain unverified.

[Architecture](ARCHITECTURE.md) · [Deployment](DEPLOYMENT.md) · [Static fallback](docs/index.html)

The GitHub Pages site serves the contents of `docs/`. Open a fictional case,
decide what you would check, reveal the assessment and expand evidence rows.
The walkthrough uses precomputed synthetic reports. It has no uploads, API calls
or credentials. For a local preview run `python3 -m http.server 8080 --bind 127.0.0.1 --directory docs`
from the repository root and open http://127.0.0.1:8080/.

## What the local app adds

- Review extracted roles, organizers, program names and literal supporting passages.
- See recruitment fees, premature identity requests, lookalike domains and unusual pay combinations.
- Approve public terms for bounded Produck research where authorized and available.
- Inspect source excerpts, contradictions, unresolved claims and individual attempts.
- Export an assessment as text or use the browser print dialog for PDF.

## Start the local workspace

From the repository root with the existing Python environment, run

    cd backend
    ../.venv/bin/python -E -s -B -m offercheck.api

Open http://127.0.0.1:8000/. This command enables local assessment only. A
restart cannot replenish exhausted installation capacity. The optional provider
mode is documented below for approved free usage with available capacity.
The hosted service has its own entry point. The remaining development instructions describe local use.

## Local development

Use Python 3.13 and the existing project environment with FastAPI and Uvicorn.
For a new checkout, follow the dependency verification and approval steps in
[backend setup](backend/README.md) before any installation. The frontend uses
native HTML, CSS and JavaScript without a package build.

From the OfferCheck root, run

    .venv/bin/python -I -B backend/dev.py

Open http://127.0.0.1:8000/ and select **Try an example**. Development mode
needs no credentials and rejects live investigations. Uvicorn watches existing
Python files under backend and restarts the worker when you save changes.
Reloading discards in-memory state and may interrupt a scan. Refresh the
browser to pick up HTML, CSS or JavaScript changes. Stop with Ctrl+C.
Use the separate non-reloading server below for explicitly authorized live use.

## Local investigation workspace

From OfferCheck, start the local-only dashboard with the existing project environment:

    cd backend
    ../.venv/bin/python -E -s -B -m offercheck.api

Open http://127.0.0.1:8000/ using that exact host. **Try an example**
loads fictional text for review. It does not submit a search. **New case**
clears the form. Local-only analysis uses rules and the local directory with
limited verification coverage. It never substitutes provider fixtures.

For separately authorized live use, the backend requires the existing
`--live-free-credits` flag and its runtime credential. Keep paid overages
and automatic purchases disabled. Confirm the funding controls and balance
independently before enabling live use. No billing API is assumed.
With those settings the dashboard defaults to live research, including for
examples. Review the terms each time. Choose **Analyze locally** to decline
external checks or **Cancel** to return to editing. Do not repeat an interrupted
or uncertain submission. Evidence links open only when clicked.

The local FastAPI server processes messages and files. Only confirm public
organization, role, program and research terms, plus an optional archive year.
Sender, reference and personal location stay local. A separately labeled public program location and reviewed site candidates appear in consent when available. No browser storage or remote assets
are required. See [execution controls and hosted architecture](DEPLOYMENT.md)
before considering any hosted use.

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
    ../.venv/bin/python -E -s -B -m tests.test_dashboard | node ../frontend/dashboard.test.mjs --acceptance

The acceptance flag runs 20 uncorrected fictional cases through the dashboard DOM
stand-in, local ASGI requests, consent comparison, in-memory accounting, mocked MCP
transport, evidence interpretation and rendered report. The worker blocks networking.
This covers JavaScript behavior. Check real browser layout and keyboard interaction
separately.

The JS harness uses a synthetic stream and a minimal DOM stand-in. It does
not verify browser layout.
See [backend instructions](backend/README.md) for setup and verification.

## Architecture and Produck integration

The local FastAPI process serves three allowlisted assets on loopback. The
browser sends bounded POST requests for extraction, public term preview and
investigation. The investigation streams evidence and provider stages back
over the same request. The server rejects foreign origins, unexpected hosts
and unsupported content types. Browsers should use the exact local URL.
Use **New case** to clear the current workspace. Returning home keeps the
case in memory. Downloads and printed copies are outside the app.

The Python workflow combines deterministic indicators with optional
on-device Apple suggestions for extraction and highlights. The local assessor checks
literal excerpts and their context again. Payment, channel and placement suggestions
can supply evidence to fixed rules. The model cannot supply points or tool calls. Manual mode
omits the message. Unavailable or busy model helpers fall back to rules.
A missing organization still allows discovery with a reviewed public role or named
program. These results remain leads. Without a usable public subject the case stays
local. Live execution always requires exact confirmation of the public terms.
A malformed sender or job reference is omitted independently. Course identifiers
stay with the course. Expand **How details were identified** for local field sources.
The report separates the immediate action, key findings, five assessment dimensions,
all scored concerns and the individual provider attempts. Expand the evidence rows
to inspect excerpts, repeated sources and reviewed public citations.

For authorized live use only, the backend connects to Produck over verified
HTTPS using MCP. It checks each discovered route and access mode before
execution. It permits multiple approved investigations with up to ten executions each,
15 per server session and 40 per installation by default. There are no automatic
retries. The workflow deadline is 45 seconds.
A timed-out worker may still finish remotely. Never rerun an ambiguous
submission. The previous milestone probe is separate and must not be repeated.

| Integration | Purpose and limits |
| --- | --- |
| CompanyEnrich | Match an employer or suggest a unique candidate domain. Directory suggestions cannot establish ownership. |
| GLEIF | Look for an active exact legal name and issued LEI. Missing registration adds no points. |
| Exa | Research an organization or program, or search scoped careers hosts for a specific current title. Multiple listings need disambiguation. |
| Tavily | Research warnings, ambiguous employers, fallback vacancies and individual partnership claims. |
| Firecrawl | Check the heading on a reviewed careers host and permitted job path. Inspect independently discovered public program pages on reviewed hosts. User links are never scraped. |

A provider completion describes transport progress. The evidence inspector
separately explains supported claims, contradictions, gaps and unavailable
checks. A matching sender domain cannot prove control of a mailbox.

## Investigation reports and historical cases

Choose a scenario and select **Load example**. The messages are fictional.
The source label distinguishes live research from limited local analysis.
The score counts each distinct warning once. Repeated wording and overlapping
rules for the same placement promise do not earn extra points.

| Evidence | Heuristic points |
| --- | ---: |
| Request for account credentials | 45 |
| Upfront recruitment payment or sensitive financial or identity records | 40 each |
| Lookalike of a reviewed employer domain | 30 |
| Different title for the same reference on an approved listing | 25 |
| Fees with a placement promise, or unusually attractive earnings | 20 each |
| Selection without assessment, or moving off official channels | 15 each |
| Personal mailbox, time pressure, vague duties, unsolicited student selection with another warning | 10 each |

Only the strongest applicable minimum applies. Payment plus credentials sets a
minimum of 95. A lookalike sender plus payment or credentials sets 90. A sensitive
record request with either a lookalike sender or payment sets 85. The adjustment
adds only the gap between the individual total and that minimum. For example,
a lookalike (30) and recruitment payment (40) add 20 more to reach 90.
These are heuristic judgments about exposure to financial loss, impersonation
and account takeover. They are not calibrated fraud probabilities.

The total is capped at 100. Bands are 0–19 few detected warning signs, 20–39
caution, 40–69 high risk, 70–89 very high risk and 90–100 critical risk.
Missing evidence adds no points. Below 20, gaps in core evidence make the
result inconclusive. No score guarantees safety.
English pattern matching can miss disguised instructions or misread context.
Coverage counts supported objectives, separately from points and provider activity.
Employment cases check the employer, registry, sender domain and vacancy plus
applicable pay, fee policy, recruiter or affiliation claims. Program cases replace vacancy with program
and application checks, and track costs, refunds, hiring conditions, duration,
stipends, eligibility, issuers, certification, placement or partnerships as relevant.
The sender check compares domains. It cannot authenticate a person.
An edited or conflicting claim can leave a check unresolved even when the
reviewed value has supporting evidence. Inconclusive reports omit the score and meter.

Program research prioritizes a focused Exa query and a complementary Tavily
query. Available execution slots can limit how many objectives get a dedicated
search. Consent shows the primary terms and any alternative for a claim already
supported by Exa. Reviewed partners can scope the search to their own domain.
A proposed unfamiliar organization requires a separate opt-in and grants no
domain trust. Cancel if a proposed term is private or incorrect.

Program comparisons use bounded provider excerpts. A reviewed organizer's
publication can establish its own advertised terms. Corroboration of a named
partnership requires the relevant partner's own statement about the organizer
and program. Issuer and accreditation checks require separately reviewed
authorities. Titles, reviews and unreviewed publishers remain leads. Undated organizer excerpts can support descriptive claims, but cannot establish current availability. Current comparisons use a conservative 365-day publication window.
Archived cases do not assume today's terms applied historically. A contradiction
keeps the objective unresolved and does not automatically add fraud points.

The local pay parser separates workload, duration and response deadlines.
It derives an hourly range only for a stated hourly amount or comparable pay
and workload periods. One contextual rule checks the lower bound against
100 for USD, GBP, EUR or an unqualified dollar sign, or 5,000 for INR, and
requires outreach warnings plus vague duties or skipped screening. These are heuristic screening
thresholds, not labor-market benchmarks. The parser does not convert currencies.
An unqualified dollar sign does not establish a particular country.

A disclosed education fee, application form or affiliation claim alone adds no
points. A fee combined with a placement promise warrants caution (+20). A payment
required for work uses the existing upfront payment rule (+40).

Use **Print / Save PDF** or **Download text** on a finished report.
Exports include reviewed employer and title, normalized pay, evidence, points, links when
available, limitations and the creation time in UTC. Original message text,
sender address and local reference fields are omitted. Review before sharing.
A public vacancy URL may itself contain a job number.

A date header older than 30 days, more than a day ahead or unclear skips current
vacancy checks. Mark an older email manually if no header is detected.
Historical and role-less cases can still research the organization through Exa
and seek advisory leads through Tavily. Only a separately approved year can be
added to the advisory query. A title year cannot establish publication date.
The search is limited to six advisory results and can miss relevant advisories.
A current vacancy fallback can use a Tavily execution instead.
Present-day registry and directory entries cannot establish historical status.

### Optional text PDFs on macOS

The optional helper uses the system PDFKit framework. From backend with
the existing development environment and compiler, build it locally with

    TMPDIR="$PWD/../.venv" /usr/bin/clang -fobjc-arc -framework Foundation -framework PDFKit pdf.m -o ../.venv/offercheck-pdf

Reload the dashboard and select **Screenshot / PDF**. Limits are 5 MiB, 12 pages and
8,000 characters. Encrypted, copy-restricted or textless pages are rejected.
Review the extracted text for layout errors or hidden text before approving
terms. Native parsing runs in a timed child process with a minimal environment.
It is not a security sandbox. Keep macOS updated. Rebuild the Vision helper
using the earlier command for the smaller screenshot text threshold.
Linux local use supports pasted text, manual review and rules without these
helpers or the Apple model.

### Internal fixtures

The offline tests and static fixture generator use simulated providers. They
are separate from the investigation server. Keep generated examples internal until publication is approved.
Never publish the workspace, fixture build or local API as a live application.
