# OfferCheck hosted pilot

These instructions apply only to a separately approved pilot service. Keep the submitted service, main branch, render.yaml and static demo unchanged. The original deployment instructions describe the rules-only release.

## Current operator checklist

The database has already been initialized. Skip the setup sections. Use only the separate pilot on branch `post-submission/phase-2`. Keep the database gate disabled, `HOSTED_RESEARCH=check`, `FREE_ONLY_CONFIRMED=no` and the provider key absent.

1. From the isolated checkout run the following checks. The first uses a disposable PostgreSQL cluster. The second checks the deployed pilot over HTTPS, sends only a fixed fictional rules case, and stops if research is configured. It never sends an invitation or provider request.

   ```sh
   cd /Users/adit/Developer/Quackathon/OfferCheck/post-submission
   env -i PATH=/opt/homebrew/opt/postgresql@18/bin:/usr/bin:/bin .venv/bin/python -I -B backend/postgres_integration.py &&
   env -i PATH=/usr/bin:/bin .venv/bin/python -I -B backend/pilot_smoke.py
   ```

2. Check the account limits below. Record only the expiry with timezone, remaining free credits, enforced stop, refill status, worst-case cost and Render expiry. Include MCP setup, search, execution and failed or timed-out requests. Require a known upper bound for five searches and five executions plus setup. No account evidence means no activation.
3. After approval deploy the audited revision to the pilot only, keeping the flags above. Repeat the smoke check and verify the revision in Render Events. At 320px and desktop widths check navigation, extraction, corrections, keyboard focus, results, interrupted connections and refresh without resubmission. A startup check cannot establish continuing database availability.
4. Stop until the one-case window and cost cap are explicitly approved. Follow [live acceptance](#future-live-acceptance) only after approval.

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
| CASE_EXECUTIONS | 5 maximum in hosted research |
| INVITE_EXECUTIONS | 5 for the invitation window |
| RUNS_PER_MINUTE | 3 in this example, global rolling minute, range 1–30 |
| PILOT_STAGE | invite by default. limited requires separate approval. |
| INVITE_DIGESTS | Exactly one lowercase SHA-256 digest for invite mode. Unset in check and limited modes. |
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

1. Leave the owner gate disabled. Generate a unique 64-character random lowercase hex invitation in a local password manager. Compute its SHA-256 digest locally over the exact ASCII text without a newline. Never use a web hashing service. Give only the operator the code. Supply only its digest to Render.
2. In one pilot environment update set `PILOT_STAGE=invite`, `INVITE_DIGESTS` to the digest, `CASE_EXECUTIONS=5`, `INVITE_EXECUTIONS=5`, `CREDITS_EXPIRE_AT` to the **earliest** of the approved window end, database policy expiry and verified credit expiry less a safety margin (UTC Unix seconds). Set the provider key directly as a secret, `FREE_ONLY_CONFIRMED=yes` and `HOSTED_RESEARCH=on`. Keep all existing database restrictions, signing key and global limits. Confirm /health shows pilot true and the dashboard reports paused. Never rely on live_available alone.
3. Using an approved owner session with verified TLS and restricted networking, enable just the unused pilot policy. Require exactly one returned row. On uncertainty pause immediately. Never put the owner credential in the application.

```sql
UPDATE offercheck.policy SET enabled=1
WHERE current_database()='offercheck_2uq9' AND id=1 AND enabled=0
  AND trial=0 AND ceiling=20 AND expires>EXTRACT(EPOCH FROM clock_timestamp())+120
  AND NOT EXISTS (SELECT 1 FROM offercheck.runs)
RETURNING ceiling, trial, to_timestamp(expires);
```

4. Verify an uninvited browser shows rules only. On the operator device redeem the code, paste only the GSoC case below and confirm Google as organizer, review the public preview and approve once. The invitation controls admission, not the subject. Keep it private. One admission consumes the window even across cancellation, code changes or restart. Immediately pause using the SQL below, including after any interruption. Compare actual search and execution counts with the credit delta. Verify citation dates, official employer ownership and exact listing relevance. A company match cannot authenticate a sender. A missing listing is inconclusive. Add sanitized claim-level regression cases only after reviewing real evidence.
5. Keep anonymous access closed until separate approval and full reconciliation. Later remove the digest, switch to `PILOT_STAGE=limited` while paused and set a separately approved database trial ceiling of 1–5 with an approved cutoff. The same trial number independently bounds anonymous admissions, discoveries and executions. One active run at a time, one admission per signed cookie, no unresolved executions and a settled invitation with a completed execution are required. Cookie deletion does not reset the shared ceilings. A completed execution alone does not establish evidence quality.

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


## Production release and rollback

Record the pilot revision, previous rules-only revision, policy expiry and aggregate counts. Require the full offline suite, real PostgreSQL tests, disabled hosted smoke check, mobile checks, reconciled invitation and separate release approval. Promote the exact reviewed revision with research disabled first. Keep a single writer service and the original ledger. Never attach a second active deployment or reset usage. A temporary free database cannot support persistent research beyond expiry. Keep production rules-only unless durable free accounting and spending controls are confirmed. Changes to main and the submitted service require separate approval.

Treat an unexpected debit, wrong access state, missing accounting, transport failure or disclosure as a stop condition. Use [Render rollback](https://render.com/docs/rollbacks) only after stopping research.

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

### First controlled case

Use this synthetic input once, only during the authorized invitation window.

```text
Program: Google Summer of Code
Organizer: Google
Open-source contributor program. Apply via https://summerofcode.withgoogle.com/
```

The supplied URL is a claim. Never crawl it automatically. Review the preview for the program name and organizer only, with no sender, private URLs or personal identifiers. Stop if extraction or public terms are incorrect. Compare the actual provider excerpts against the [program homepage](https://summerofcode.withgoogle.com/) and [Google FAQ](https://developers.google.com/open-source/gsoc/faq). Record program description and exact application channel separately. An organizer match cannot establish current enrollment, eligibility, payment terms or an open application cycle. Do not use the offline fixture as proof. If discovery misses the homepage, check the search domain scope before changing evidence rules.

Next, only with separate approval and an independently reviewed allowance, check Harvard CS50x material access versus certificate fees, then a fictional Google recruitment fee request from a mismatched test domain. Keep the sender and fee language out of outbound searches. The initial gate deliberately excludes these follow-ups. Never delete a run to regain an invitation.

### Portfolio release

After pilot acceptance and final approval, verify the original service still tracks main at the approved base. Fast-forward only if main remains an ancestor of the reviewed commit. If either branch changed, stop for review. Manually deploy the reviewed revision to the existing service, retaining its hostname, free plan and existing render.yaml. Use HOSTED_RESEARCH=off and FREE_ONLY_CONFIRMED=no with no database or provider secrets on the original service. Confirm hosted=true, pilot=false, live_available=false, then check assets, extraction and a fictional fee warning. The pilot-specific smoke script deliberately requires database_checked and must not be used on the original URL. If any check fails, roll the original service back to its recorded previous deploy with research off. No database migration is part of this release.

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
