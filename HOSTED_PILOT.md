# OfferCheck hosted pilot

These instructions apply only to a separately approved pilot service. Keep the submitted service, main branch, render.yaml and static demo unchanged. The original deployment instructions describe the rules-only release.

## Go or no-go

1. Confirm eligibility and separate approval for resources, deployment and each live test. Confirm workspace free capacity, no automatic charges for bandwidth or build minutes, and the provider's enforced free-only cutoff with paid overages and auto-refill disabled for **all five routes**. If any item is uncertain, leave research off. No live test or provider balance check is part of setup.
2. [Render Free](https://render.com/docs/free) permits one active free database per workspace. It expires after 30 days. Check the actual expiry in the dashboard. This is a short pilot. Stop and reconcile before expiry. Never replace an expired ledger to restore capacity.
3. The reported 450-credit balance and disabled paid overages do not establish the expiry or auto-refill policy. Do not use the tentative January 5 date as a confirmed expiry. Plan independent limits for execution attempts, anonymous trial attempts and invitation attempts. An execution is not a credit. Include discovery, failed calls and worst-case route costs in the operator's free allocation review. The app does not query a billing API. The billing flag below is an operator attestation, not automatic verification.

## Database setup after approval

1. Use **offercheck-db → Info** in Singapore. Do not create a second database. Confirm PostgreSQL 18.7 and the reported 2027-02-01 expiry. Copy only the non-secret **Database** name, which can differ from the service name. Leave public inbound blocked until a separate networking change is authorized.
2. Use the [external hostname](https://render.com/docs/postgresql-creating-connecting) for certificate verification. Render internal certificates are self-signed. After explicit authorization, under **Info → Networking** allow only the operator’s temporary public IP as a /32 for setup. Later add only the pilot service’s [Connect → Outbound ranges](https://render.com/docs/outbound-ip-addresses). Never add a worldwide rule. If creating the web service first, leave both research switches off. Remove the temporary operator IP after setup. Ranges are shared within a region. Never disable TLS verification.
3. Use a trusted database client with a verified external TLS connection to the dedicated database as owner. Enter credentials only in the client's protected connection settings. Do not put them in SQL, chat, command arguments, a terminal prompt, logs or files. Verify the target with the following read-only query. Stop if the database name is unexpected, TLS is false, or the schema or runtime role already exists. Preserve any existing ledger and signing key.

```sql
SELECT current_database(), ssl,
       to_regnamespace('offercheck') IS NOT NULL AS schema_exists,
       to_regrole('offercheck_runtime') IS NOT NULL AS role_exists
FROM pg_stat_ssl WHERE pid = pg_backend_pid();
```

   Execute [pilot.sql](backend/pilot.sql) once, then [pilot-role.sql](backend/pilot-role.sql), stopping on error. If the database name differs from `offercheck`, in the secured client only, replace the two occurrences of `ON DATABASE offercheck` with `ON DATABASE "actual_database_name"` using the verified name. Keep the schema name `offercheck` unchanged. The scripts are for a fresh, dedicated database only. They restrict public schema creation and temporary tables. Never run against a shared or existing database.
4. In the client's secure role editor set a random password for `offercheck_runtime` and enable login. Do not grant it membership in any other role. Keep all other role privileges off. If role administration is unavailable, stop. Never use the owner URL for the app. The ID-only update grant enables the row lock. The ID constraint fixes the sole policy row at 1.
5. Generate a random 32-byte signing key in a secure secret manager, encoded as 64 lowercase hexadecimal characters. Obtain the SHA-256 digest of the **ASCII hex string** without a newline using an approved offline tool. Only the digest goes into the database. Keep the key stable. A mismatch disables access.
6. Initialize the disabled policy in the same secured SQL client. Replace the two placeholders with a UTC stop time ending in +00 and the **digest only**. Stop at least 48 hours before database expiry. This example limits the pilot to seven days, 20 executions and zero anonymous capacity pending approval. Reduce the ceiling if required by the free allocation.

```sql
INSERT INTO offercheck.policy(id,ceiling,trial,enabled,expires,key_tag)
VALUES (1,20,0,0,EXTRACT(EPOCH FROM LEAST(
    CAST('<UTC stop time>' AS timestamptz),now()+interval '7 days'))::bigint,
    '<64 lowercase hex digest>');
```

## Separate Render web service

The separate [pilot blueprint](render.pilot.yaml) declares only a free web service with research off and no secrets. Use **New → Web Service**, the approved development revision, same region, Python 3, root blank, Free compute, auto-deploy off, health check `/health`. Do not point the submitted service to this branch. Use a fresh project environment on CPython 3.13 Linux x86-64. The driver lock also allows the CPython 3.13 macOS arm64 test wheel.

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
| PILOT_DATABASE_NAME | Exact Database field from Info. Defaults to offercheck. Use the same name as in the role grants. |
| PILOT_DATABASE_PASSWORD | Runtime role password entered directly as a Render secret. Never use the owner password. |
| CREDITS_EXPIRE_AT | Leave unset until the operator verifies expiration with Produck. Set to a conservative UTC cutoff in Unix seconds before credit expiry. Required only for live mode. |
| VISITOR_SIGNING_KEY | Stable secret from setup step 5 |
| GLOBAL_EXECUTIONS | 20 in this example. The lower of this value and the database ceiling applies. |
| CASE_EXECUTIONS | 5 in this example, range 1–12 |
| INVITE_EXECUTIONS | 10 in this example, lifetime allowance per code |
| RUNS_PER_MINUTE | 3 in this example, global rolling minute, range 1–30 |
| INVITE_DIGESTS | Optional comma-separated lowercase SHA-256 digests of independent random high-entropy codes, no spaces. Hash the exact code text. Leave empty to disable invitations. |
| PRODUCK_API_KEY | Backend runtime only, configure only when separately authorized. Never test by printing it. |

Render supplies PORT and RENDER_EXTERNAL_HOSTNAME. The existing backend requires the Render hostname. No uploads, native AI or external provider access are needed for rules analysis.

## Staged validation and stop procedure

- Before any provider activity, validate both driver platforms in approved isolated project environments. Install the additional lock only after package review. Use the build checks above and run the command below from the isolated checkout with an approved PostgreSQL installation on PATH. It starts a fresh private Unix-socket cluster with no TCP listener or account credentials. It exercises the actual migration, runtime grants, concurrent admissions, transaction rollback, cancellation, global cap, unresolved dispatches, emergency pause and a physical database restart. Missing tools are a failed prerequisite. The offline SQLite fixture cannot substitute for this test.

```sh
for n in 1 2 3 4 5; do
  env -i PATH=/opt/homebrew/opt/postgresql@18/bin:/usr/bin:/bin .venv/bin/python -I -B backend/postgres_integration.py || break
done
```

- On the Homebrew Mac, expect three PASS lines on each run and restart counters of visitor 3, global 4, reserved 0. Each run creates its own temporary cluster. Never point the test at Render or the local service.
- Initially deploy with research **off**, billing **no** and no provider key. Confirm the rules-only experience. For the database-only check enter the runtime host, database name, password, signing key and quota settings in the pilot service Environment, set HOSTED_RESEARCH to **check**, and save and redeploy only if authorized. Expect `availability=database_checked`, `live_available=false` and `pilot=false` in /health. The startup probe checks the policy lock and counts. It cannot authorize a provider call, even if the database gate is accidentally enabled. A failed probe stays in rules mode. This check does not validate database writes or paid-service controls.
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
