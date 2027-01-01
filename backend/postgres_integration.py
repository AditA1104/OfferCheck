"""Opt-in, disposable PostgreSQL cluster. No network listener, DSN or real credentials."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from check_driver import validate
from offercheck.pilot import Pilot
from offercheck.usage import Limits, Denied


def check(ok):
    if not ok:
        raise AssertionError


def denied(fn,code):
    try:
        fn()
    except Denied as exc:
        check(exc.args==(code,))
    else:
        raise AssertionError


@contextmanager
def server(bindir,work,*,rehearsal=False):
    # Trust is confined to a fresh 0700 Unix socket directory. No TCP/IP.
    check(work.stat().st_mode & 0o077 == 0)
    def run(name,*args):
        subprocess.run([str(bindir/name),*args],cwd=work,check=True,timeout=45,
            env={"HOME":str(work),"LC_ALL":"C","PATH":"/usr/bin:/bin"},
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE if name=="initdb" else subprocess.DEVNULL)
    run("initdb","-D","data","-U","fixture_owner","-E","UTF8","--no-locale",
        "--auth-host=reject","--auth-local=trust")
    if rehearsal:
        hba=work/"data/pg_hba.conf"
        hba.write_text("local offercheck_2uq9 offercheck_runtime scram-sha-256\n"+hba.read_text())
    # Use the absolute socket path, without interpolating shell arguments into pg_ctl.
    check(len(os.fsencode(work))<90 and "'" not in str(work))
    with (work/"data/postgresql.conf").open("a") as conf:
        conf.write("\nlisten_addresses=''\nunix_socket_directories='"+str(work)+"'\n"
                   "unix_socket_permissions=0700\nlog_statement='none'\nlog_min_error_statement=panic\n")
    def control(action):
        run("pg_ctl","-D","data","-w","-t","30","-m","fast",action)
    control("start")
    try:
        yield lambda:control("restart")
    finally:
        control("stop")


def exercise(pg,work,restart):
    def db(user="fixture_owner",name="offercheck",autocommit=False):
        return pg.connect(host=str(work),port=5432,user=user,dbname=name,autocommit=autocommit,
            options="-c search_path=offercheck -c statement_timeout=2500 -c lock_timeout=1200",
            connect_timeout=3)
    with db(name="postgres",autocommit=True) as owner:
        owner.execute("CREATE DATABASE offercheck")
    def runtime():
        return db("offercheck_runtime")
    key=secrets.token_bytes(32)
    limits=Limits(application=5,investigation=3,session=5,concurrency=2,per_minute=30)
    pilot=Pilot(runtime,key,limits)
    with db(autocommit=True) as owner:
        for name in ("pilot.sql","pilot-role.sql"):
            owner.execute((HERE/name).read_text(),prepare=False)
        owner.execute("ALTER ROLE offercheck_runtime LOGIN")
        owner.execute("""INSERT INTO policy VALUES(1,5,5,0,
            CAST(EXTRACT(EPOCH FROM now()) AS BIGINT)+900,%s)""",(pilot.tag,))
    for sql in ("UPDATE policy SET enabled=1","DELETE FROM calls","CREATE TABLE scratch(x int)"):
        try:
            with runtime() as app:
                app.execute(sql)
        except pg.errors.InsufficientPrivilege:
            continue
        raise AssertionError
    visitor,token=pilot.anonymous()
    denied(lambda:visitor.begin("disabled",{"company":"A"},3),403)
    with db() as owner:
        owner.execute("UPDATE policy SET enabled=1")
    try:
        with pilot.transaction() as (q,_):
            q("INSERT INTO runs VALUES(?,?,?,1,1,1,0)",("rollback","test","test"))
            raise ValueError
    except sqlite3.Error:
        pass
    with db() as owner:
        check(owner.execute("SELECT count(*) FROM runs").fetchone()==(0,))
    print("PASS PostgreSQL migration, role boundaries, disabled gate and rollback")
    barrier=threading.Barrier(4)
    def race(i):
        actor=pilot.identify(token)[0] if i<2 else pilot.anonymous()[0]
        barrier.wait(timeout=10)
        try:
            return actor.begin(str(i),dict(company=str(i)),3)
        except Denied as exc:
            check(exc.args[0] in (403,429))
    with ThreadPoolExecutor(4) as pool:
        accepted=list(filter(None,pool.map(race,range(4))))
    check(sorted(p.budget for p in accepted)==[2,3])
    check(len({p.ledger.session for p in accepted})==2)
    a,b=accepted
    a.dispatch("exa","execute","uncertain")
    denied(lambda:b.dispatch("exa","execute","uncertain"),409)
    b.stop("gleif")
    denied(lambda:b.dispatch("gleif","execute","cancelled"),409)
    with db() as owner:
        owner.execute("UPDATE policy SET enabled=0")
    denied(lambda:b.dispatch("exa","execute","paused"),403)
    denied(lambda:a.dispatch("tavily","search"),403)
    check(a.finish()["attempts"]==1 and b.finish()["attempts"]==0)
    denied(lambda:b.dispatch("exa","execute","closed"),409)
    print("PASS concurrent reservations, cancellation, ambiguous dispatch and emergency stop")
    restart()
    pilot=Pilot(runtime,key,limits)
    with db() as owner:
        owner.execute("UPDATE policy SET enabled=1")
        owner.execute("UPDATE runs SET started=started-120")
    actor,_=pilot.anonymous()
    snapshot=actor.status()
    print("Restart counters: visitor=%d global=%d reserved=%d" %
          (snapshot["remaining"],snapshot["application_remaining"],snapshot["reserved"]),flush=True)
    # The unresolved debit survives restart. The next anonymous visitor can
    # reserve at most one investigation, even with four executions left globally.
    check(snapshot["application_remaining"]==4)
    check(snapshot["remaining"]==3)
    check(snapshot["reserved"]==0)
    check(snapshot["availability"]=="ready")
    with db() as owner:
        keys={row[0] for row in owner.execute("SELECT id FROM runs")}
    check(keys=={a.key,b.key})
    for i in range(4):
        if pilot.digest("request:"+str(i)) in keys:
            denied(lambda:actor.begin(str(i),dict(company="fresh"),3),409)
        if pilot.digest("request:"+str(i))==a.key:
            denied(lambda:actor.begin("again",dict(company=str(i)),3),409)
    c=actor.begin("c",dict(company="C"),3)
    d=pilot.anonymous()[0].begin("d",dict(company="D"),3)
    check((c.budget,d.budget)==(3,1))
    def spend(permit):
        for i in range(permit.budget):
            permit.dispatch("exa","execute",permit.key+str(i))
            permit.complete("exa")
        denied(lambda:permit.dispatch("exa","execute","excess"),403)
        permit.finish()
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(spend,[c,d]))
    final=pilot.anonymous()[0].status()
    check(final["application_remaining"]==0)
    check(final["remaining"]==0)
    with db() as owner:
        check(owner.execute("SELECT count(*),sum(done) FROM calls WHERE stage='execute'").fetchone()==(5,4))
        check(owner.execute("SELECT sum(held),sum(active) FROM runs").fetchone()==(0,0))
    print("PASS physical restart, duplicate protection and exact global ceiling")


def rehearse(pg,work):
    """Run the real bootstrap SQL in a separate socket-only test cluster."""
    from init_pilot import DATABASE, ROLE, Halt, initialize, check_grants
    def local(user="fixture_owner",database=DATABASE,password=None):
        return pg.connect(host=str(work),port=5432,dbname=database,user=user,
                          password=password,connect_timeout=3,options="-c search_path=pg_catalog")
    with local(database="postgres") as db:
        db.autocommit=True
        db.execute(pg.sql.SQL("CREATE DATABASE {}").format(pg.sql.Identifier(DATABASE)))
    runtime,tag=secrets.token_hex(32),secrets.token_hex(32)
    with local() as db:
        initialize(db,pg,runtime,tag)
    try:
        with local() as db:
            initialize(db,pg,runtime,tag)
    except Halt:
        pass
    else:
        raise AssertionError
    with local(ROLE,password=runtime) as db:
        db.execute("SET TRANSACTION READ ONLY")
        check_grants(db,tag)
    print("PASS disposable initialization, duplicate refusal, SCRAM login, runtime grants and disabled policy")


def main():
    if not sys.flags.isolated or os.geteuid()==0:
        sys.exit("Use an unprivileged project Python with -I -B.")
    # Ignore ambient client configuration. Only this process is affected.
    path=os.environ.get("PATH","")
    os.environ.clear()
    initdb=shutil.which("initdb",path=path)
    if not initdb or not (Path(initdb).resolve().parent/"pg_ctl").is_file():
        sys.exit("BLOCKED PostgreSQL initdb and pg_ctl are required. No test ran.")
    if sys.argv[1:] not in ([],["--rehearse-setup"]):
        sys.exit("Unexpected arguments.")
    rehearsal=bool(sys.argv[1:])
    pg=validate()
    with tempfile.TemporaryDirectory(prefix=".pg-",dir=HERE.parent) as folder:
        work=Path(folder)
        os.environ["HOME"]=folder
        with server(Path(initdb).resolve().parent,work,rehearsal=rehearsal) as restart:
            if rehearsal:
                rehearse(pg,work)
            else:
                exercise(pg,work,restart)


if __name__=="__main__":
    try:
        main()
    except subprocess.CalledProcessError as err:
        if b"shmget" in (err.stderr or b"") and b"Operation not permitted" in err.stderr:
            sys.exit("BLOCKED initdb cannot allocate System V shared memory. No database tests ran.")
        sys.exit("PostgreSQL fixture setup or control failed.")
    except Exception as err:
        # Line numbers only. Never expose driver messages, parameters or stack locals.
        tb=err.__traceback__
        lines=[]
        while tb:
            if tb.tb_frame.f_code.co_filename==__file__:
                lines.append(str(tb.tb_lineno))
            tb=tb.tb_next
        sys.exit("PostgreSQL integration failed at fixture lines "+", ".join(lines))
