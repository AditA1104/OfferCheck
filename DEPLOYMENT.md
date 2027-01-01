# OfferCheck operating limits and deployment plan

For the separate, disabled-by-default post-submission pilot see [Hosted pilot setup](HOSTED_PILOT.md). The following release configuration remains rules-only.

## Primary deployment · Render Free Web Service

Push the approved commit to the verified repository. In Render choose New →
Blueprint and select the repository, branch main and render.yaml. Check that the
only resource is a free web service before applying. For a manual Web Service
use these same values.

| Setting | Value |
| --- | --- |
| Name | offercheck or an available name |
| Runtime / instance | Python 3 / Free, one worker |
| Branch | main |
| Root directory | Leave blank, use the repository root |
| Build command | `python -m pip install --only-binary=:all: -r backend/requirements.txt` |
| Start command | `python -m uvicorn offercheck.hosted:create --factory --app-dir backend --host 0.0.0.0 --port $PORT --workers 1 --no-access-log --limit-concurrency 32` |
| Health check path | `/health` |
| Environment variable | `PYTHON_VERSION=3.13.9` |
| Auto-deploy | Off |
| Disks, databases, secrets | None |

Render supplies PORT and RENDER_EXTERNAL_HOSTNAME. Use the default HTTPS
onrender.com address. Custom hosts are intentionally rejected. Do not configure
a Produck key. Avoid the platform-specific macOS wheel lock on Linux.
The free service can sleep when idle. Its ephemeral filesystem cannot safely
preserve cumulative provider accounting. Hosted research is disabled.

After deployment visit /health and check ready and hosted are true and
live_available is false. Paste a fictional offer with a registration fee into
the dashboard and verify the risk finding and hosted rules label. Redact
before pasting because extraction sends text to the server as you type.

## Local live recording

From the repository root with the existing runtime credential and free-only
provider controls, stop the previous server and run the following once.

    cd backend
    ../.venv/bin/python -E -s -B -m offercheck.api --live-free-credits --investigation 12 --seconds 45 --session 48 --application 144 --approve-application-ceiling 144

For later restarts omit the approval flag and its value. The existing database
is retained. With 96 prior attempts the approved 144 ceiling allows at most
48 additional dispatches before holds. Executions are distinct from credits.

## Optional fallback · GitHub Pages

The checked-in `docs/` contains the static release. It is ready to serve from a
public GitHub repository with Pages enabled. The static folder needs no backend.
No server functions, secrets, package installation or build action are needed.
Use a public repository only after reviewing repository contents and history.

From the repository root, after approval and with the intended GitHub remote
already configured as `origin`, review and publish the staged changes.

    git diff --cached --check
    git diff --cached --stat
    git commit -m "Release OfferCheck investigation workspace and interactive case demo"
    git push -u origin main

In GitHub, open **Settings → Pages → Build and deployment**. Select **Deploy
from a branch**, choose **main** and **/docs**, then **Save**. If GitHub CLI
is already authenticated and Pages has never been enabled, the equivalent
initial setup is

    gh api --method POST 'repos/{owner}/{repo}/pages' -f 'source[branch]=main' -f 'source[path]=/docs'
    gh api 'repos/{owner}/{repo}/pages' --jq '.html_url'

Check the published home page, one case, both reveal controls, next-case
navigation and the return link. All cases must show the synthetic label.
If Pages is already configured for this branch and directory, pushing
the release updates the site. Skip the creation command.

To refresh the demo, preserve the previous `dist/release/` under a different
name, then run the following from the repository root and inspect the diff.

    .venv/bin/python -E -s -B backend/build_demo.py --release
    cp dist/release/*.html dist/release/dashboard.css docs/
    git diff -- docs/

The same generated files can be served by a static folder host. Never upload
the project root, backend, local runtime files or profile directories.


## Local live deployment boundary

The local live server is for one trusted user on loopback. Run one worker
without hot reload for live use. Keep the existing host and origin checks,
peer verification, proxy isolation, restrictive CSP, disabled access logs,
request limits and exact asset allowlist. The public rules service uses a separate startup factory. The local custom header prevents ordinary cross-origin
forms from submitting requests. It is not authentication against local processes.

The backend checks configuration only when explicitly enabled. Provide its
credential at runtime through an operator-controlled secret injector. Never
put it in a command line, image, repository, browser, report, crash dump or
log. Only the backend authenticates to the fixed Produck MCP endpoint over
verified TLS. Keep redirects and automatic retries disabled.

The reported 495 remaining hackathon credits are a user-provided snapshot.
There is no confirmed per-execution conversion or balance feed. Check the
provider account independently before live use. If free-only service cannot
be guaranteed, keep live access disabled. Require a hard provider spending
stop and no paid fallback. Do not use an execution budget as a monetary cap.

## Execution controls

The backend accepts these optional integer flags alongside its existing live
opt-in. Invalid values prevent startup. No limit comes from a browser request.

| Flag | Default | Meaning |
| --- | ---: | --- |
| `--investigation` | 10 | Maximum 12 distinct executions per case |
| `--seconds` | 45 | Overall waiting budget, 1–45 seconds |
| `--session` | 15 | Execution attempts across all tabs during one server process |
| `--application` | 40 | Persistent ceiling across runs sharing the installation database |
| `--concurrency` | 1 | Concurrent investigations, maximum three |
| `--per-minute` | 4 | Live admissions in a rolling minute, maximum 30 |

These are conservative execution defaults chosen independently of credits.
A smaller application limit lowers the stored ceiling. A larger value by itself cannot raise it. Specify the intended ceiling on every subsequent restart, including after an approved increase. Starting with defaults can lower a higher ceiling again. The CLI uses its own session
and shares the application ledger. The historical milestone probe is outside
the product workflow and must not be run again.

### Larger budgets and recovery

Check the current free balance and hard spending stop separately. Only use a higher limit if the worst-case cost of the chosen additional requests is covered. There is no verified conversion. If costs cannot be bounded, stay local. The following example uses 48 execution attempts per session and 96 **cumulative** attempts across the installation. These are illustrative values, never a claim that 96 executions fit the allowance.

From the repository root, after explicit operator approval to raise an existing ceiling, stop old workers, then run

    cd backend
    ../.venv/bin/python -E -s -B -m offercheck.api --live-free-credits --investigation 12 --session 48 --application 96 --approve-application-ceiling 96

On subsequent starts from backend omit the one-time approval flag

    ../.venv/bin/python -E -s -B -m offercheck.api --live-free-credits --investigation 12 --session 48 --application 96

The approval number must equal the requested application limit. No attempt count, outstanding hold or duplicate protection is cleared. For example, 40 recorded executions under a new ceiling of 96 leave at most 56 before reservations and the session limit. A zero session balance and a zero installation balance have different causes. Review the dashboard before changing either.

The first upgraded live startup copies the original calls into a table with an individual attempt key in a single transaction. The old table remains as `calls_v1` for recovery and is excluded from current totals. Never run an older server against the migrated file. A lock indicates contention. Stop competing writers and check health. Persistence failures require checking storage availability and permissions. Accounting conflicts require operator reconciliation. Never repeat a submission to diagnose these errors.

SQLite in the private, ignored `.offercheck-usage/` directory stores random
request and session identifiers, times, reservations, fingerprints of approved
search scopes and provider requests, provider names, stages and outcome flags.
No messages, files, query text, reply bodies, sender domains or credentials
are stored by the ledger. Fingerprints can be vulnerable to guessing public
terms. Protect the directory and exclude it from distribution and diagnostics.
Retain it across restarts. A separate installation has separate counters.

Each admission reserves available capacity transactionally. Every live execution
is recorded just before the network write. A write failure can overcount.
Discovery searches are tracked separately. MCP initialization traffic is not a
provider execution. A provider status returned through MCP counts as a response,
including a non-success status. This does not imply usable evidence or a credit
charge. The report gives the per-run counts. Loopback health exposes aggregate
attempts and responses including those from interrupted runs. Credits remain
unknown. Availability does not probe connectivity or validate a credential.

A repeated request ID is rejected. Equal public terms are blocked while active,
for 60 seconds from admission and while an execution is unresolved. Identical
pending provider requests are blocked across different scopes too. This can
block distinct emails about the same role. A cancellation or disconnect stops
subsequent work and releases unused capacity. In-flight writes cannot be recalled.
An interrupted process may leave a durable hold. Stop the service and reconcile
the ledger against provider records before operator recovery. Never delete
the ledger to retry, replay ambiguous requests or reset a spending limit.
There is no automated reconciliation or credit settlement.

## Future hosted Produck access

Do not proxy the current API or expose the local server. Hosting it unchanged
would transmit raw messages and native file inputs. The following split is a
requirement for hosted live research only.

1. Keep message parsing, context, scoring, OCR, sender and reference checks,
   evidence joining and exports on the user's device. Use a trusted local
   companion or a separately reviewed client-side implementation. Never expose
   the local file or text endpoints to a hosted origin. A hosted client without
   local capabilities should offer public-field-only manual entry.
2. Use a separate authenticated research service with a narrow typed request
   containing only reviewed public fields, fixed objective identifiers and an
   idempotency identifier. Reject extra fields, free-form queries, user URLs,
   uploads and raw messages. Reconstruct templates server-side. Bind a short-lived
   single-use consent record to the authenticated user and canonical public terms.
   Return bounded public evidence for local comparison. Do not forward cookies,
   credentials or identifying headers to providers.
3. Deploy credential-bearing workers in a private network with access only
   to the secret manager, usage store and the approved TLS destination. Keep
   secrets outside the frontend build and CI artifacts. Restrict Firecrawl to
   independently discovered reviewed paths. Disable it if destination and
   redirect restrictions cannot be enforced. Treat all replies as untrusted.
4. Require authenticated access, verified origin and CSRF controls, TLS,
   secure session expiry, per-account and per-IP rate limits, bounded pending
   queues and request-size limits at ingress. Rate-limit expensive local-helper
   equivalents separately. Prevent buffering, caching, logging and replay of
   event streams. Propagate disconnects and cancellation to workers.
5. Replace single-host SQLite with shared transactional admission across all
   replicas and workers. Enforce account, session, organization and global
   ceilings, concurrent leases and durable idempotency. Fail closed on outages.
   Reconcile unknown attempts with authoritative records before releasing holds.
   Integrate confirmed billing events only if available. Add alerts on unusual
   rates, pending calls and budget depletion, plus an operator kill switch.
6. Retain only operational counters and the minimum identifiers needed for
   reconciliation. Define expiry and access policies before launch. Disable
   request capture, analytics, session replay and body or header logging.
   Test cross-account isolation, quota races, disconnects, overload, redirects,
   unavailable secrets and billing lockout in an isolated environment before
   approving any external test.

Apple Vision, PDFKit and Foundation Models require compatible local Apple
hardware and software and the relevant installed helpers. A Linux host or
ordinary browser cannot run those native helpers for a visitor. Keep text and
manual input plus deterministic rules available. Do not silently substitute
cloud OCR or remote model inference.

## Gateway diagnostics and recovery

A discovery stage includes worker scheduling, TLS context preparation, connection,
MCP initialization, the initialized notification and the search tool request.
Only a search dispatch increments discovery attempts. Initialization is not a
provider execution. Three simultaneous discovery timeouts followed by a separate
fallback timeout can account for about 30 seconds and zero attempts. Elapsed time
does not establish which network or server component stalled.

Inspect the trace and the report's provider diagnostics. Categories include
configuration, queue, connection, DNS, TLS, authentication, initialization,
session, ledger, blocked dispatch, discovery, execution and response validation.
A connection timeout alone cannot identify a DNS or TLS fault. No raw exception,
header, session identifier, search content or credential belongs in diagnostics.
The transport reuses a verified TLS context within one provider session. It
still opens and closes each connection and does not retry or follow redirects.
A failed case no longer disables live review for the next case. Budget, duplicate,
unresolved submission and consent controls still apply.

## Public page approval

Firecrawl accepts independently discovered program, education and partner pages on reviewed HTTPS hosts. Exact user links are excluded from automatic extraction. A supplied reviewed host can scope a search after consent. Directory candidates can scope Exa searches but cannot grant publication authority. The backend rejects sensitive paths, parameters and unexpected reported destinations. Returned redirect URLs must independently pass the same owner and path checks. Validating metadata cannot enforce what a remote crawler visits before replying. Keep the provider’s own network restrictions in place. The Produck transport never follows redirects.

## Static showcase for a free hosting tier

From the repository root, run `.venv/bin/python -E -s -B backend/build_demo.py --release` once to generate a fresh `dist/release/`. The builder refuses to overwrite an existing directory. The checked-in docs directory mirrors this output for GitHub Pages. It contains fictional read-only cases and CSS, with no credential, uploads or live calls. Review before publishing. Keep the interactive app on loopback for the live demo.

Before recording, run both offline commands in the README. Check the dashboard
in both themes at desktop and phone widths. Tab through the consent dialog and
expand each provider attempt and evidence row. Verify a course code stays out of
the job reference field, and check an impersonation case for the fee warning.
Use the same approved session and installation limits on restart. Leave the
ledger in place and stop if a submission outcome is unknown.

After publication approval, use an existing free static host with manual folder upload. Select only `dist/release/` with `index.html` at its root. Skip build commands, server functions and environment variables. Check that the home page, CSS, case links and return links load and every page displays the synthetic demonstration label. No account or deployment is created by this build.

On Linux, use Python 3.13 with a separately verified compatible dependency set. Check platform-specific wheel hashes before installation. Text analysis uses the deterministic fallback. The static output needs no Python runtime.

## Manual verification after separate authorization

1. Confirm the provider's free-only stop, remaining balance and local ledger
   capacity. Use the existing opt-in server on loopback. Do not repeat the
   legacy probe or an unresolved submission.
2. Load a fresh fictional case. Verify that the consent dialog contains public
   fields only. Cancel once and check that usage has not changed.
3. For an approved fresh scope, confirm once. Inspect the trace, discovery and
   execution counts, provider responses, coverage and any citations. A timeout
   before search can leave both counters at zero. Preserve only phase labels,
   counts and timing for troubleshooting.
4. Use a different authorized case with a program and named affiliation.
   Check that approval is requested anew, only the selected terms are used,
   and unsupported or conflicting claims stay unresolved. Compare actual
   charges independently. Stop on ambiguity or unexpected billing.
