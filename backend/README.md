# Investigation backend

Use Python 3.13 in the project environment. Run these from backend.

    ../.venv/bin/python -I -B offline.py
    ../.venv/bin/python -E -s -B -m offercheck.check

The tests block network operations and allow asyncio's internal Unix
socketpair. The second command is a synthetic scenario. The full offline suite requires
the project environment with FastAPI.

## Offline dashboard acceptance

From this directory with the existing Node runtime and project environment, run

    ../.venv/bin/python -E -s -B -m tests.test_dashboard | node ../frontend/dashboard.test.mjs --acceptance

The dashboard test starts acceptance.py as an isolated child. The worker accepts
only the four local test routes via standard input and replaces the model and
Produck transport with fixtures. Its SQLite ledger is in memory. It has no listener.

## Interactive release server

Use the existing project environment from this backend directory. Stop old workers first. Only after confirming a free-only allowance with paid overages disabled and a credential already injected at runtime, run

    ../.venv/bin/python -E -s -B -m offercheck.api --live-free-credits --investigation 12 --seconds 45

The first live startup upgrades the usage ledger transactionally. Visit http://127.0.0.1:8000/ and check remaining capacity. See [execution controls](../DEPLOYMENT.md) before changing limits. Do not run the CLI probe for release validation.

## Manual provider test

Only with the environment key already configured and free credits confirmed
without overages, run once:

    ../.venv/bin/python -E -s -B -m offercheck.check --live-free-credits

This is a new investigation, separate from the previous two-route smoke test.
The CLI prompts for approval and shares the installation ledger. It sends public Microsoft company and
Software Engineer queries. It uses a fictional lookalike and payment request
locally. A partial report with unavailable checks exits 1. Do not repeat
ambiguous attempts. The flag cannot enforce provider billing limits.

## HTTP interface

After approval, run the installer from backend with network access to PyPI:

    ../.venv/bin/python -I -B install_verified.py

It checks the exact reviewed requirements and uses the packaging library
bundled with project pip. Resolution uses the approved exact version
for each active dependency and only version-specific PyPI metadata. It stops on conflicts or unknown packages.
It does not backtrack. Only verified wheels enter temporary .venv staging.
The first successful resolution writes requirements.lock before installation.
Keep this platform-specific file for later runs. Existing pins must match
PyPI metadata and the downloaded bytes. The installer requires network
access to recheck metadata and acquire wheels, but pip installs locally with
--no-index. Staged wheels are discarded. The lock is not proof that pip
finished successfully. Rerunning reinstalls the pinned packages in .venv.

Rerun offline.py and confirm that no HTTP tests skip. Launch with:

    ../.venv/bin/python -E -s -B -m offercheck.api

In another terminal, send a local-only request:

    curl -q -N --noproxy '*' http://127.0.0.1:8000/investigate \
      -H 'Content-Type: application/json' -H 'X-OfferCheck: 1' \
      -d '{"company":"Microsoft","title":"Software Engineer","domain":"micr0soft.example","message":"Pay the registration fee.","mode":"local"}'

Optional reference is a 3–31 character alphanumeric job ID with optional hyphens, compared locally. Domain
must be a hostname, never an address or URL. No message history. Live usage metadata stays in the installation ledger. A
same-origin frontend can POST with fetch and consume SSE data frames.
GET /health exposes readiness. Never render sources as HTML or auto-open
links. No cross-origin access, reverse proxies or public deployment.

Live HTTP testing requires both the server flag --live-free-credits and
a configured server credential. Each live request needs mode live, exact
confirmed fields and a fresh 32-character lowercase hex request_id. See
[execution controls](../DEPLOYMENT.md) for limits and ambiguity handling. Use only on a
trusted single-user machine, since other local processes can send requests.

## Boundaries and assumptions

- POST /extract reads a local message. POST /ocr accepts only PNG or JPEG
  bytes. POST /preview returns public search terms. Live /investigate requires
  a confirmed object matching those terms exactly. Never put private data
  in employer or title. Syntax checks cannot detect all personal names.
- Unknown employers need a unique exact directory name and an eligible
  candidate domain for vacancy search. The domain is a lead. Directory
  matches alone never establish ownership. Ambiguous cases keep registry
  and independent research available without automatically fetching a site.
- By default each investigation reserves up to ten execution slots. Distinct follow-up queries can reuse a provider. Three worker threads. No retries. 15 seconds per stage,
  45 seconds overall waiting. Already dispatched blocking calls can finish
  after cancellation or timeout. No follow-up execution after discovery timeout.
- Exa failure or no match redirects Tavily to careers search in place of
  independent research. Firecrawl accepts reviewed vacancy patterns or independently discovered publications on approved hosts. Its internal redirect behavior is outside the client's control.
  Page metadata must match before a heading can support a vacancy.
- Search citations are leads. A matching role alone does not identify the
  specific offer. A supplied reference narrows title matches. An inactive
  registry match warrants review, not an accusation. Message rules are
  English heuristics and may miss context. No identity or safety guarantee.
- Scores sum local rule weights and same-reference title conflicts, capped
  at 100 with the strongest applicable combination minimum. Bands start at
  20 for caution, 40 for high, 70 for very high and 90 for critical.
  Missing checks add zero. Synthetic citations suppress all outbound links.

## Context and excerpt policy

The local API launched by offercheck.api uses the optional Apple Foundation
Models helper for extraction when present. It has no provider tools. Model
output is untrusted. Only supported fields and exact source quotations survive,
and validated suggestions can inform fixed context rules. Local rules
determine points once per category. Offsets refer to Unicode code points in
the original text. The UI resolves excerpts locally instead of copying them
into provider requests or command-line reports.

On macOS 26 with an existing Swift compiler, the helper can be rebuilt from
backend without dependencies:

    TMPDIR="$PWD/../.venv" /usr/bin/swiftc -parse-as-library -module-cache-path "$PWD/../.venv/swift-cache" -o ../.venv/offercheck-context context.swift

The interface shows “Local rules” when generation cannot run. No settings
changes or remote inference are needed. Vision and language generation have
separate runtime requirements.

A dated header older than 30 days, more than a day ahead or ambiguous suppresses
current listing comparisons. This is a conservative review policy, not a
vacancy expiration date. Use the older email checkbox for undated archives.
The company directory and registry still describe present-day records.
A personal mailbox adds a caution signal only. A missing title adds no points.
A generic pitch, high rewards for little work or channel switching may add
points when supported by the message. Currency and phrasing heuristics are
illustrative, not labor market data.
