"""Operator-only initial setup for a fresh Singapore pilot. Never imported by the web service."""
import hashlib
import logging
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
DATABASE = "offercheck_2uq9"
ROLE = "offercheck_runtime"
STOP = "2027-01-29 00:00:00+00"
HOST = re.compile(r"dpg-[a-z0-9-]+\.singapore-postgres\.render\.com")


class Halt(Exception):
    """Contains only an operator-safe, fixed explanation."""


def validate_fields(host, owner, password, runtime, signing, verify):
    if not HOST.fullmatch(host):
        raise Halt("Enter only the full Singapore external hostname, without a URL or port.")
    if not verify and (not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,62}",owner)
                       or owner == ROLE or not password):
        raise Halt("Check the database owner fields.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}",runtime):
        raise Halt("Use a random runtime password of 32–128 letters, digits, hyphens or underscores.")
    if not re.fullmatch(r"[0-9a-f]{64}",signing):
        raise Halt("Use exactly 64 lowercase hex characters for the signing key.")
    if runtime == signing or (not verify and password in (runtime,signing)):
        raise Halt("Use independent values for the owner, runtime role and signing key.")


def connect(pg,host,user,password):
    if not HOST.fullmatch(host):
        raise Halt("Unexpected database host.")
    return pg.connect(host=host,port=5432,dbname=DATABASE,user=user,password=password,
                      sslmode="verify-full",sslrootcert="/etc/ssl/cert.pem",
                      gssencmode="disable",connect_timeout=8,application_name="offercheck-setup",
                      options="-c search_path=pg_catalog -c lock_timeout=3000 -c statement_timeout=10000")


def check_target(db,user):
    if not db.pgconn.ssl_in_use or db.info.server_version//10000 != 18:
        raise Halt("Expected a verified PostgreSQL 18 connection.")
    if db.execute("SELECT current_database(),current_user").fetchone() != (DATABASE,user):
        raise Halt("Unexpected database or role. Stop.")


def migration(name):
    # Use the same reviewed migrations as the disposable integration suite.
    # The connection context owns the single transaction across both scripts.
    source=(HERE/name).read_text(encoding="utf-8")
    start,sep,body=source.partition("BEGIN;")
    if (not sep or any(line and not line.startswith("--") for line in start.splitlines())
            or not body.strip().endswith("COMMIT;") or body.count("COMMIT;")!=1):
        raise Halt("Migration boundaries changed. Review before use.")
    body=body.strip().removesuffix("COMMIT;")
    if name=="pilot-role.sql":
        if body.count("ON DATABASE offercheck ")!=2:
            raise Halt("Review the database grants before use.")
        body=body.replace("ON DATABASE offercheck ",f'ON DATABASE "{DATABASE}" ')
    return body


def initialize(db,pg,runtime,tag):
    ready=db.execute("""SELECT
        to_regnamespace('offercheck') IS NULL AND to_regrole('offercheck_runtime') IS NULL,
        NOT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname NOT IN ('pg_catalog','information_schema')
                    AND left(n.nspname,3)<>'pg_' AND c.relkind IN ('r','p','f','m')),
        (SELECT rolcreaterole AND oid=(SELECT datdba FROM pg_database WHERE datname=current_database())
         FROM pg_roles WHERE rolname=current_user),
        now() < %s::timestamptz""",(STOP,)).fetchone()
    if not ready[0] or not ready[1]:
        raise Halt("Existing role, schema or data detected. No changes. Use Verify only for an existing pilot.")
    if not ready[2]:
        raise Halt("Database owner with role creation privilege required. Do not elevate the web role.")
    if not ready[3]:
        raise Halt("The pilot setup window has ended.")
    for name in ("pilot.sql","pilot-role.sql"):
        db.execute(migration(name),prepare=False)
    db.execute("""INSERT INTO offercheck.policy(id,ceiling,trial,enabled,expires,key_tag)
                  VALUES(1,20,0,0,extract(epoch FROM least(now()+interval '7 days',
                         %s::timestamptz))::bigint,%s)""",(STOP,tag))
    # Like psql's password change, libpq creates a salted SCRAM verifier locally.
    # The plaintext runtime password never becomes SQL.
    verifier=db.pgconn.encrypt_password(runtime.encode(),ROLE.encode(),b"scram-sha-256")
    if not verifier.startswith(b"SCRAM-SHA-256$"):
        raise Halt("Expected a SCRAM verifier. Setup stopped.")
    db.execute(pg.sql.SQL("ALTER ROLE offercheck_runtime LOGIN PASSWORD {}").format(
        pg.sql.Literal(verifier.decode("ascii"))))


def verify_runtime(db,tag):
    db.execute("SET TRANSACTION READ ONLY")
    check_target(db,ROLE)
    check_grants(db,tag)


def check_grants(db,tag):
    row=db.execute("""SELECT enabled=0 AND trial=0 AND ceiling=20 AND key_tag=%s
                      AND expires>extract(epoch FROM now())
                      AND expires<=extract(epoch FROM %s::timestamptz)
                      FROM offercheck.policy WHERE id=1""",(tag,STOP)).fetchone()
    if row!=(True,):
        raise Halt("Disabled policy, expiry or signing key mismatch. Preserve the ledger and investigate.")
    permitted=db.execute("""SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls OR rolinherit)
        AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
        AND NOT has_schema_privilege('offercheck','CREATE')
        AND NOT has_schema_privilege('public','CREATE')
        AND NOT has_database_privilege(current_database(),'TEMP')
        AND has_column_privilege('offercheck.policy','id','UPDATE')
        AND NOT has_table_privilege('offercheck.policy','INSERT,DELETE,TRUNCATE')
        AND NOT EXISTS (SELECT FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
            WHERE c.relnamespace='offercheck'::regnamespace AND c.relkind='r' AND a.attnum>0
              AND has_column_privilege(c.oid,a.attnum,'UPDATE')
              AND (c.relname,a.attname) NOT IN (('policy','id'),('runs','active'),('runs','held'),('calls','done')))
        AND has_column_privilege('offercheck.runs','held','UPDATE')
        AND has_column_privilege('offercheck.runs','active','UPDATE')
        AND has_column_privilege('offercheck.calls','done','UPDATE')
        AND has_table_privilege('offercheck.runs','INSERT')
        AND has_table_privilege('offercheck.calls','INSERT')
        AND NOT has_table_privilege('offercheck.runs','DELETE,TRUNCATE')
        AND NOT has_table_privilege('offercheck.calls','DELETE,TRUNCATE')
        FROM pg_roles r WHERE rolname=current_user""").fetchone()
    if permitted!=(True,):
        raise Halt("Runtime privileges differ from the intended grants. Leave the pilot off.")
    db.execute("SELECT * FROM offercheck.runs,offercheck.calls LIMIT 0")


def operate(pg,values,verify=False):
    host,owner,password,runtime,signing=values
    validate_fields(*values,verify)
    tag=hashlib.sha256(signing.encode("ascii")).hexdigest()
    stage="Owner connection failed. Check the external host, /32 rule, TLS trust and owner details."
    try:
        if not verify:
            with connect(pg,host,owner,password) as db:
                check_target(db,owner)
                stage="Setup failed. Check role administration and schema permissions. Do not retry blindly."
                initialize(db,pg,runtime,tag)
                stage="Commit outcome unknown. Use Verify only. Never repeat initialization."
        stage="Runtime verification failed. Check connectivity and saved values. Use Verify only."
        with connect(pg,host,ROLE,runtime) as db:
            verify_runtime(db,tag)
    except Halt:
        raise
    except Exception:
        raise Halt(stage) from None
    return "PASS · Runtime TLS, grants and disabled policy verified. Remove the temporary /32 now."


def main():
    if len(sys.argv)!=1 or not sys.flags.isolated or os.geteuid()==0:
        sys.exit("Use the documented isolated launch command without arguments.")
    logging.disable(logging.CRITICAL)
    if any(name.startswith(("PG","SSL_")) for name in os.environ):
        sys.exit("Use the documented clean environment.")
    os.environ["HOME"]=str(HERE/".no-user-profile")
    sys.path.insert(0,str(HERE))
    from check_driver import validate
    import tkinter as tk
    from tkinter import ttk
    pg=validate()
    root=tk.Tk()
    root.title("OfferCheck · Singapore database setup")
    panel=ttk.Frame(root,padding=20)
    panel.pack()
    ttk.Label(panel,text="offercheck_2uq9 · PostgreSQL 18 · TLS verify-full").pack(anchor="w")
    fields=[]
    for label in ("External hostname only","Owner username","Owner password",
                  "New or saved runtime password","Saved signing key · 64 lowercase hex characters"):
        ttk.Label(panel,text=label).pack(anchor="w",pady=(10,2))
        field=ttk.Entry(panel,width=54,show="•",exportselection=False)
        field.pack()
        fields.append(field)
    status=tk.StringVar(value="Initialize once on an empty database. Verify only needs the host and last two fields.")
    def run(verify):
        values=tuple(field.get() for field in fields)
        for field in fields:
            field.delete(0,tk.END)
        status.set("Checking…")
        root.update_idletasks()
        try:
            status.set(operate(pg,values,verify))
        except Halt as problem:
            status.set(str(problem))
        except Exception:
            status.set("Unexpected failure. Do not repeat setup. Use Verify only.")
    root.report_callback_exception=lambda *_:status.set("Stopped. Review setup before continuing.")
    ttk.Label(panel,textvariable=status,wraplength=460).pack(anchor="w",pady=14)
    ttk.Button(panel,text="Verify only",command=lambda:run(True)).pack(side="left")
    ttk.Button(panel,text="Initialize disabled pilot",command=lambda:run(False)).pack(side="right")
    root.mainloop()


if __name__=="__main__":
    try:
        main()
    except Exception:
        sys.exit("Setup window unavailable. Check the project Python, Tk and pinned driver.")
