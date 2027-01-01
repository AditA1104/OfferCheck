# OfferCheck hosted pilot

These instructions apply only to a separately approved pilot service. Keep the submitted service, main branch, render.yaml and static demo unchanged. The original deployment instructions describe the rules-only release.

## Go or no-go

1. Confirm eligibility and separate approval for resources, deployment and each live test. Confirm workspace free capacity, no automatic charges for bandwidth or build minutes, and the provider's enforced free-only cutoff with paid overages and auto-refill disabled for **all five routes**. If any item is uncertain, leave research off. No live test or provider balance check is part of setup.
2. [Render Free](https://render.com/docs/free) permits one active free database per workspace. It expires after 30 days. Check the actual expiry in the dashboard. This is a short pilot. Stop and reconcile before expiry. Never replace an expired ledger to restore capacity.
3. The reported 450-credit balance and disabled paid overages do not establish the expiry or auto-refill policy. Do not use the tentative January 5 date as a confirmed expiry. Plan independent limits for execution attempts, anonymous trial attempts and invitation attempts. An execution is not a credit. Include discovery, failed calls and worst-case route costs in the operator's free allocation review. The app does not query a billing API. The billing flag below is an operator attestation, not automatic verification.

## One-time database setup on the Mac

Use the existing **offercheck-db**, Singapore, PostgreSQL 18.7, database **offercheck_2uq9**, reported expiry February 1, 2027. Keep inbound access blocked until setup. Never point this procedure at the submitted service or another database. No other database client is required.

1. **Completed locally.** The operator confirmed PASS for the disposable initialization rehearsal. There is no need to repeat it unless the setup code changes. To reproduce it in Terminal, use the following command. It uses the installed Homebrew PostgreSQL 18 and project Psycopg, creates a private Unix-socket cluster, and checks the new migration wrapper, duplicate refusal, SCRAM password login and disabled policy. It never connects to Render.

   ```sh
   cd /Users/adit/Developer/Quackathon/OfferCheck/post-submission
   env -i PATH=/opt/homebrew/opt/postgresql@18/bin:/usr/bin:/bin .venv/bin/python -I -B backend/postgres_integration.py --rehearse-setup
   ```

   The rehearsal is separate from the five successful concurrency and restart runs. It does not connect to Render or validate external TLS.

2. Use your existing secure password manager to generate and save **two independent values**. Make the runtime password 32–128 random characters from letters, digits, hyphens and underscores. Make the signing key 64 random lowercase hexadecimal characters (32 bytes). Keep both stable. These are the only two secrets needed later on the web service. Never use an online generator. Keep owner credentials separate.

3. Launch the local [setup window](backend/init_pilot.py) from the same directory. Do not use terminal recording or screen sharing. This command contains no credentials.

   ```sh
   env -i PATH=/usr/bin:/bin .venv/bin/python -I -B backend/init_pilot.py
   ```

4. When ready to initialize, in **Render → offercheck-db → Info → Networking**, add only the Mac’s current public IPv4 address followed by `/32` and save. Use the dashboard's current IP option if available. Never use a private LAN address, a shared broad range or `0.0.0.0/0`. If you cannot identify a stable public address, stop. The [external endpoint](https://render.com/docs/postgresql-creating-connecting) supports certificate verification. Render’s internal self-signed endpoint does not support verify-full.

5. In **Info → Connections**, confirm the Database field is `offercheck_2uq9`. Enter the external hostname alone in the local window. It is the part after `@` and before the port or slash in the External Database URL, ending in `.singapore-postgres.render.com`. Do not paste the whole URL. Enter the owner username and password from Render, then the saved runtime password and signing key. Use only the masked fields, preferably password manager autofill. Do not place credentials in shell commands, SQL, files, chat or screenshots.

6. Select **Initialize disabled pilot** once. Close the window after the result. **Remove the temporary /32 and save immediately, even on failure.** Confirm external access is blocked again. The assistant never needs the input values. Only share the fixed PASS or failure text.

The initializer requires verified TLS, PostgreSQL 18, the matching owner and empty target. It applies [pilot.sql](backend/pilot.sql) and [pilot-role.sql](backend/pilot-role.sql) in a single transaction using the confirmed database name. It calculates the signing-key digest locally and uses libpq to create the SCRAM verifier locally. Plaintext passwords never become SQL. The disabled policy starts with **20 global executions, zero anonymous executions and enabled=0**. It expires at the earlier of seven days from initialization and January 29, 2027 at 00:00 UTC. No provider is contacted.

**PASS** requires a second, read-only connection as `offercheck_runtime` to verify TLS, grants and the disabled policy. If the outcome is uncertain, never repeat initialization or recreate the role. Use **Verify only** with the external hostname, runtime password and signing key, leaving both owner fields blank. Temporarily allow the operator /32 only for that check, then remove it again. On a mismatch, preserve the ledger and investigate. Do not grant admin permissions to the web service or disable TLS verification.

## Separate Render web service

The separate [pilot blueprint](render.pilot.yaml) declares only a free web service with research off and no secrets. After separate push and deployment approval, use **New → Web Service**, name **offercheck-research-pilot**, branch `post-submission/phase-2` at the approved revision, region **Singapore**, Python 3, root blank, Free compute, auto-deploy off, health check `/health`. Do not point the submitted service to this branch. Use a fresh project environment on CPython 3.13 Linux x86-64. The driver lock also allows the CPython 3.13 macOS arm64 test wheel.

For the first deploy set only the non-secret variables in [render.pilot.yaml](render.pilot.yaml), including `HOSTED_RESEARCH=off` and `FREE_ONLY_CONFIRMED=no`. Leave database secrets and provider credentials unset. Confirm rules-only operation first.

Once the pilot exists, open **offercheck-research-pilot → Connect → Outbound**. Copy all [outbound CIDRs](https://render.com/docs/outbound-ip-addresses) for that service. Under **offercheck-db → Info → Networking**, allow those CIDRs only and save. These ranges are shared by services in the region. Keep the dedicated role, password and verified TLS in place. If no ranges are listed, keep access blocked and stop. Leave the submitted service and its monitoring untouched.

Build command after dependency approval and review

```sh
python -m pip install --only-binary=:all: -r backend/requirements.txt && python -m pip install --only-binary=:all: --require-hashes -r backend/hosted.lock && python -m pip check && python -I -B backend/check_driver.py
```

The additional lock pins the [Psycopg wheel](https://pypi.org/project/psycopg/3.3.3/#files), [binary implementation](https://pypi.org/project/psycopg-binary/3.3.3/#files) and [typing extensions](https://pypi.org/project/typing-extensions/4.16.0/#files). Check release advisories and wheel metadata before installation. Do not bypass a failed hash or dependency check. The original application requirements are separate from the driver lock. Never install Linux binaries in the local Mac environment.

Start command

```sh
python -m uvicorn offercheck.hosted:create --factory --app-dir backend --host 0.0.0.0 --port $PORT --workers 1 --no-access-log --limit-concurrency 32
```

Set these under the **pilot web service → Environment**. Use secret values only in server-side runtime configuration. Never include credentials in Git, frontend assets, shell history or build output.

| Variable | Initial setting or source |
| --- | --- |
| PYTHON_VERSION | 3.13.9 |
| HOSTED_RESEARCH | off |
| FREE_ONLY_CONFIRMED | no |
| PILOT_DATABASE_HOST | External PostgreSQL hostname only, without scheme, port, path or credentials. The backend fixes runtime role offercheck_runtime and port 5432. It requires verify-full and the system CA bundle. |
| PILOT_DATABASE_NAME | `offercheck_2uq9` (required for this pilot). |
| PILOT_DATABASE_PASSWORD | Saved runtime password from step 2 entered directly as a Render secret. Never use the owner password. |
| CREDITS_EXPIRE_AT | Leave unset until the operator verifies expiration with Produck. Set to a conservative UTC cutoff in Unix seconds before credit expiry. Required only for live mode. |
| VISITOR_SIGNING_KEY | Stable signing key from step 2. Use the original value, not its digest. |
| GLOBAL_EXECUTIONS | 20 in this example. The lower of this value and the database ceiling applies. |
| CASE_EXECUTIONS | 5 in this example, range 1–12 |
| INVITE_EXECUTIONS | 10 in this example, lifetime allowance per code |
| RUNS_PER_MINUTE | 3 in this example, global rolling minute, range 1–30 |
| INVITE_DIGESTS | Optional comma-separated lowercase SHA-256 digests of independent random high-entropy codes, no spaces. Hash the exact code text. Leave empty to disable invitations. |
| PRODUCK_API_KEY | Backend runtime only, configure only when separately authorized. Never test by printing it. |

Render supplies PORT and RENDER_EXTERNAL_HOSTNAME. The existing backend requires the Render hostname. No uploads, native AI or external provider access are needed for rules analysis.

## Staged validation and stop procedure

- Local PostgreSQL 18.7 passed five operator-run ledger tests. The pilot build checks the Linux driver separately. To repeat the original local concurrency suite, use the following commands. Install the additional lock only after package review. Use the build checks above and run the command below from the isolated checkout with an approved PostgreSQL installation on PATH. It starts a fresh private Unix-socket cluster with no TCP listener or account credentials. It exercises the actual migration, runtime grants, concurrent admissions, transaction rollback, cancellation, global cap, unresolved dispatches, emergency pause and a physical database restart. Missing tools are a failed prerequisite. The offline SQLite fixture cannot substitute for this test.

```sh
for n in 1 2 3 4 5; do
  env -i PATH=/opt/homebrew/opt/postgresql@18/bin:/usr/bin:/bin .venv/bin/python -I -B backend/postgres_integration.py || break
done
```

- On the Homebrew Mac, expect three PASS lines on each run and restart counters of visitor 3, global 4, reserved 0. Each run creates its own temporary cluster. Never point the test at Render or the local service.
- For the database-only check set PILOT_DATABASE_HOST, PILOT_DATABASE_NAME, PILOT_DATABASE_PASSWORD and VISITOR_SIGNING_KEY in the pilot Environment. Change HOSTED_RESEARCH to **check**, keep FREE_ONLY_CONFIRMED at **no**, leave PRODUCK_API_KEY unset and save and redeploy only if authorized. Expect `availability=database_checked`, `live_available=false` and `pilot=false` in /health. The startup probe checks the policy lock and counts. It cannot authorize a provider call, even if the database gate is accidentally enabled. A failed probe stays in rules mode. This check does not validate database writes or paid-service controls.

**Stop here until separately authorized.** No live access is needed for setup.

### Future live acceptance

- Keep policy.enabled at 0. Only after confirmed credit expiry, free-only controls and authorization, enter the cutoff and provider credential directly in the pilot Environment and set FREE_ONLY_CONFIRMED to yes and HOSTED_RESEARCH to on. Check the service reports pilot capability. The dashboard requests POST /access on the same origin with an empty JSON object. It should report paused. GET /health never allocates a trial or performs a database or provider check. Missing driver, invalid configuration, a bad signing key, database failure or exhausted limits must leave rules usable.
- For a separately approved controlled test, keep trial at 0 and issue one invitation. Use an approved synthetic public subject. As database owner enable the gate only for the approved window. Enable anonymous trials only after the test succeeds and a public pilot is authorized. A changed trial ceiling includes earlier anonymous usage.

```sql
UPDATE offercheck.policy SET trial=0, enabled=1 WHERE id=1;
-- Later, only after public trial approval for this example allocation
UPDATE offercheck.policy SET trial=10 WHERE id=1;
```

- Anonymous access permits one admitted investigation per signed first-party browser cookie. Clearing cookies can create a new identity. The shared anonymous ceiling, global ceiling, minute limit and two concurrent live runs still apply. Each invitation shares one allowance across browsers and admits at most one run per rolling minute. Remove its digest to revoke future admissions. A trial is consumed on admission even if cancelled. Unused execution holds are released on normal completion or cancellation.
- Use **Refresh status** after capacity changes. No investigation is automatically retried. A cancelled or disconnected dispatch may already have reached a provider. Never rerun an ambiguous submission. Verify provider billing separately.
- Immediate stop as owner

```sql
UPDATE offercheck.policy SET enabled=0 WHERE id=1;
SELECT count(*) AS executions, count(*) FILTER (WHERE done=0) AS unresolved
FROM offercheck.calls WHERE stage='execute';
SELECT count(*) FILTER (WHERE active=1) AS active_runs, sum(held) AS held
FROM offercheck.runs;
```

The gate blocks new admissions and subsequent search and execution authorizations. Already authorized requests can finish. Also set HOSTED_RESEARCH to off and FREE_ONLY_CONFIRMED to no. If database access fails, keep research disabled. Never erase or refund unresolved entries, restart with a fresh budget or rotate the signing key as a recovery shortcut. Reconcile any crash holds separately before considering reactivation.

Only pseudonymous keyed digests, provider names, stages, timestamps and accounting counters enter the application tables. No raw invite codes, messages, sender details, IP addresses, public queries or provider bodies are stored there. Hosting infrastructure may retain operational metadata. Retire the isolated pilot after reconciliation under the approved retention policy.


## Rollback

First pause the database gate, then turn the pilot flags off. Preserve outstanding holds and all accounting rows. Use the pilot service Events page to roll back to its previous verified **rules-only** deploy, or suspend the pilot if none exists. Confirm that /health reports live_available=false and pilot=false. Leave the submitted service at 49bb5f9. A code rollback must never restore an old quota snapshot.

## Acceptance record for the next authorized session

No live acceptance results have been collected. Record only revision, environment, case ID, provider, stage, elapsed time, counts, public citation host and claim outcome. Never collect request or response dumps, cookies, account screenshots, private content or personal browser history.

| Gate | Pass criteria |
| --- | --- |
| Driver and PostgreSQL | Both target platforms pass check_driver.py and the socket-only integration suite. A missing executable or skipped test is a blocker. |
| Hosted rules | After a cold start, the indicator recovers or offers reconnect. Draft edits cause no requests. Extract details sends redacted content only to the service. No provider admission occurs. |
| Hosted database check | Startup reports database_checked. Live requests remain rejected. If the database becomes unavailable, a new check startup reports failure while rules continue working. |
| Bounded research | Confirm account-specific expiry, free-only stop and separately approved cap first. Review public fields for each case, authorize once, and compare execution counts with billing. Pause immediately on uncertainty. |
| Anonymous pilot | With public access separately approved, a fresh visitor can review terms without an invitation. Exhausted, interrupted or cookie-blocked sessions retain rules access. Confirm one trial per cookie and the persistent global ceiling. |

For the Chrome discrepancy, compare the status category and response type of GET /health and the outcome of POST /access in **authorized isolated profiles**. An HTML loading page, a failed network request, a rejected origin and an unavailable cookie are different failures. Check a normal fresh profile first. Do not open personal profiles, bypass browser protections, or repeat an investigation. Confirm small-screen navigation, keyboard focus and evidence links on the authorized pilot.

### Research cases awaiting authorization

Run only cases covered by the approved test window and execution allowance. No case below prescribes a verdict. Compare each claim with the actual dated publication and an independent source where appropriate.

| Case | Check separately |
| --- | --- |
| Harvard CS50x | Course identity, free materials, graded access, certificate fees and enrollment route |
| Google Summer of Code | Contributor status, eligibility, stipend conditions, application cycle and route |
| Explore Microsoft | Current published program, supported regions, eligible students, open roles and actual application link |
| Corizo | Training fees, refund terms, promised internship conditions, affiliation and placement evidence |
| CORESTAFF | Exact employer or staffing entity, regional domain, listing, recruiter identity and payment demands |
| Fictional impersonation | Public employer evidence versus a mismatched sender, recruitment fee and private-data request |

Use the six new offline cases in frontend/acceptance.mjs as regression controls. Do not send fixture recipients or fictional private data to providers. When a claim remains unresolved, identify whether it was missed at extraction, omitted during planning, unavailable from a provider, returned without a relevant excerpt, filtered for weak attribution, or unsupported on the actual page. A valid response by itself supports no claim.
