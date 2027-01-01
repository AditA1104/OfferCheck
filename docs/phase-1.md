# Phase 1 review of 49bb5f9

## Connection and evidence

The dashboard previously treated a failed fetch, JSON decoding error and UI
initialization failure alike. Chrome profiles can differ in site permissions,
extensions and network behavior. The observed difference does not identify a
cause. Fetch cannot reliably distinguish filtering from a network failure.
Check the displayed category and HTTP status first. If diagnosis later requires
a browser, compare only the health request status and blocking reason across
profiles. Never collect headers, bodies, screenshots of submissions or HAR files.

The dashboard now tries GET /health at most three times per connection cycle,
with waits of 1.5 and 4 seconds. Each attempt allows 30 seconds hosted or 5
seconds local. Access denials and rate limits require manual recovery. Reconnect
refreshes capabilities only. An interrupted live submission remains ambiguous.
Never repeat it to find out whether it ran.

A ready service can still have research disabled. The hosted factory excludes
live clients, fixtures, the ledger and macOS helpers. The boundary blocks
preview and uploads. The API rejects live submissions and rewrites report
labels. Changing just the dashboard or setting a credential cannot enable live
research. The static demo is a separate fixture build.

The workflow streams transport completion before response validation. The
dashboard now waits for validation before marking a step done. A validated
response can still have zero relevant findings. Attempt summaries retain
failure type and phase. Evidence for an employer does not authenticate a sender.

## Proposed hosted pilot, pending approval

Keep public rules available independently. Add a separate invite-only mode
with expiring, revocable invitations, a secure same-origin session, CSRF
protection and per-invite plus global limits. Keep public health anonymous.
Discover live permissions and remaining capacity separately after authentication.
Keep uploads and native AI disabled. Require explicit redaction and submission
before hosted extraction in the pilot. Reconstruct the public preview on the
server, compare it exactly at submission and require fresh consent. Keep raw
text, sender, reference, private links and attachments out of provider calls,
logs and durable storage. Preserve fixed MCP templates and verified TLS.

| Candidate | Decision criterion |
| --- | --- |
| Web service filesystem and SQLite | Reject for hosted accounting. A redeploy can lose the ceiling and duplicate history. |
| Render Postgres | First choice if a free instance is available through the pilot and reconciliation period. Require a shutdown before expiry and no automatic paid conversion. |
| External managed Postgres such as Neon | Consider if Render retention is inadequate. Requires separate approval for another account, network path and metadata processor. Verify free limits, suspension, retention and TLS first. |

No plan availability or account entitlements were checked. Require a hard
zero-spend policy on both hosting and provider accounts. Execution counts alone
cannot enforce a credit ceiling. Keep live disabled unless the free allocation
and maximum exposure are known. Approve a reviewed database driver before install.

Port usage.py transactions to Postgres. Lock a shared quota row before checking
rate, concurrent holds, invitation allowance, application ceiling and duplicate
scope. Uniquely constrain request IDs and outstanding execution fingerprints.
Store only opaque IDs, keyed public-scope digests, counters, stages and timestamps.
Commit the reservation and each dispatch debit before network writes. Avoid
holding database locks across network calls. On disconnect or timeout fence
further dispatches and release only unused holds. Preserve ambiguous charges
and duplicate blocks across restarts. Fail closed on database loss, missing
ledger identity or uncertain commits. Never initialize a fresh budget on restart.
Test simultaneous workers, cancellation races, expiry, database outages and
crashes around each commit offline before any authorized live pilot.

Approval gates include eligibility for deployment changes, database and driver,
invitation policy, retention window, hard quotas and a separate live test scope.
