# OfferCheck hosted pilot

These instructions apply only to a separately approved pilot service. Keep the submitted service, main branch, render.yaml and static demo unchanged. The original deployment instructions describe the rules-only release.

## Go or no-go

1. Confirm eligibility and separate approval for resources, deployment and each live test. Confirm workspace free capacity, no automatic charges for bandwidth or build minutes, and the provider's enforced free-only cutoff with paid overages and auto-refill disabled for **all five routes**. If any item is uncertain, leave research off. No live test or provider balance check is part of setup.
2. [Render Free](https://render.com/docs/free) permits one active free database per workspace. It expires after 30 days. Check the actual expiry in the dashboard. This is a short pilot. Stop and reconcile before expiry. Never replace an expired ledger to restore capacity.
3. Plan independent limits for execution attempts, anonymous trial attempts and invitation attempts. An execution is not a credit. Include discovery, failed calls and worst-case route costs in the operator's free allocation review. The app does not query a billing API. The billing flag below is an operator attestation, not automatic verification.

## Database setup after approval

1. In Render choose **New → Postgres**. Choose the pilot workspace and region, database name `offercheck`, a dedicated owner and **Free** compute. Stop if Free is unavailable or payment is required. Record expiry and region. Do not configure an automatic upgrade.
2. Use the [external hostname](https://render.com/docs/postgresql-creating-connecting) for certificate verification. Render internal certificates are self-signed. Under database **Networking → Access Control**, replace open external access with the operator's temporary setup IP and the pilot service's [Connect → Outbound ranges](https://render.com/docs/outbound-ip-addresses). If creating the web service first, leave both research switches off. Remove the temporary operator IP after setup. Ranges are shared within a region. Never disable TLS verification.
3. In an approved secure SQL session as the owner, against the new database, run `backend/pilot.sql` once with stop-on-error enabled. The application never runs migrations. The following commands assume psql in the repository root with the correct verified connection already selected. Use a dedicated runtime role and psql's password prompt. If the database does not permit creating this role, stop and leave research off.

```sql
\set ON_ERROR_STOP on
\i backend/pilot.sql
CREATE ROLE offercheck_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
\password offercheck_runtime
GRANT CONNECT ON DATABASE offercheck TO offercheck_runtime;
GRANT USAGE ON SCHEMA offercheck TO offercheck_runtime;
GRANT SELECT ON offercheck.policy TO offercheck_runtime;
GRANT UPDATE (id) ON offercheck.policy TO offercheck_runtime;
GRANT SELECT, INSERT ON offercheck.runs, offercheck.calls TO offercheck_runtime;
GRANT UPDATE (active, held) ON offercheck.runs TO offercheck_runtime;
GRANT UPDATE (done) ON offercheck.calls TO offercheck_runtime;
```

The ID-only grant permits SELECT FOR UPDATE. A constraint fixes the policy ID at 1. The runtime role cannot change the ceilings, enable the pilot or delete history.

4. Generate a random 32-byte signing key in a secure secret manager, encoded as 64 lowercase hexadecimal characters. Compute the SHA-256 digest of the **ASCII hex string** without a newline using an approved offline tool. Only the digest goes into the database. Keep the key stable. A mismatch disables access.
5. Initialize one disabled policy. The example permits 20 total executions including at most 10 anonymous executions, for at most seven days. Adjust the numbers to the approved allocation. The expiry prompt expects a UTC timestamp ending in +00, at least 48 hours before database expiry.

```sql
\prompt 'Signing key digest (hex) ' tag
\prompt 'Stop time (UTC) ' stop_at
INSERT INTO offercheck.policy(id,ceiling,trial,enabled,expires,key_tag)
VALUES (1,20,10,0,EXTRACT(EPOCH FROM LEAST(:'stop_at'::timestamptz,
        now()+interval '7 days'))::bigint, :'tag');
```

## Separate Render web service

Use **New → Web Service**, the approved development revision, same region, Python 3, root blank, Free compute, auto-deploy off, health check `/health`. Do not point the submitted service to this branch. Use a fresh project environment on CPython 3.13 Linux x86-64. The driver lock is specific to that platform.

Build command after dependency approval and review

```sh
python -m pip install --only-binary=:all: -r backend/requirements.txt && python -m pip install --only-binary=:all: --require-hashes -r backend/hosted.lock && python -m pip check && python -c "import psycopg; assert psycopg.__version__ == '3.3.3' and psycopg.pq.__impl__ == 'binary'"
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
| PILOT_DATABASE_URL | Dedicated runtime role's external PostgreSQL URI, URL-encoded credentials, port 5432, path /offercheck, no query or fragment. Use the full dpg-….*-postgres.render.com hostname shown by Render. The backend requires verify-full with the system CA bundle. |
| VISITOR_SIGNING_KEY | Stable secret from setup step 4 |
| GLOBAL_EXECUTIONS | 20 in this example. The lower of this value and the database ceiling applies. |
| CASE_EXECUTIONS | 5 in this example, range 1–12 |
| INVITE_EXECUTIONS | 10 in this example, lifetime allowance per code |
| RUNS_PER_MINUTE | 3 in this example, global rolling minute, range 1–30 |
| INVITE_DIGESTS | Optional comma-separated lowercase SHA-256 digests of independent random high-entropy codes, no spaces. Hash the exact code text. Leave empty to disable invitations. |
| PRODUCK_API_KEY | Backend runtime only, configure only when separately authorized. Never test by printing it. |

Render supplies PORT and RENDER_EXTERNAL_HOSTNAME. The existing backend requires the Render hostname. No uploads, native AI or external provider access are needed for rules analysis.

## Staged validation and stop procedure

- Before any provider activity, verify the driver import and schema on an isolated PostgreSQL fixture. Test simultaneous admissions from distinct connections, row locking, interrupted commits and cold restarts. The offline SQLite adapter tests the accounting logic, not PostgreSQL transport or locking.
- Keep policy.enabled at 0. Only after confirmed free-only controls and authorization, set FREE_ONLY_CONFIRMED to yes and HOSTED_RESEARCH to on. Check the service reports pilot capability. The dashboard requests POST /access on the same origin with an empty JSON object. It should report paused. GET /health never allocates a trial or performs a database or provider check. Missing driver, invalid configuration, a bad signing key, database failure or exhausted limits must leave rules usable.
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
