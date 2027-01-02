"""Optional hosted accounting. Only opaque digests and counters reach Postgres."""
from contextlib import contextmanager
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time

from .usage import Denied, Limits, Permit

COOKIE = "__Host-offercheck"


def postgres(host,password,database="offercheck"):
    # Fixed role and discrete parameters prevent connection-string overrides.
    if (not re.fullmatch(r"dpg-[a-z0-9-]+\.[a-z0-9-]+-postgres\.render\.com",host)
            or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}",database)
            or not password):
        raise ValueError
    import psycopg
    if psycopg.__version__!="3.3.3" or psycopg.pq.__impl__!="binary":
        raise ValueError
    def connect():
        return psycopg.connect(host=host,port=5432,user="offercheck_runtime",
            dbname=database,password=password,sslmode="verify-full",gssencmode="disable",
            sslrootcert="/etc/ssl/certs/ca-certificates.crt",connect_timeout=3,
            options="-c search_path=pg_catalog,offercheck -c statement_timeout=2500 "
                    "-c lock_timeout=1200 -c idle_in_transaction_session_timeout=5000")
    return connect


def configure(env):
    mode=env.get("HOSTED_RESEARCH")
    if mode not in ("check","on"):
        return None
    from .mcp import configured
    try:
        cutoff=0
        if mode=="on":
            if env.get("FREE_ONLY_CONFIRMED")!="yes":
                return None
            cutoff=int(env["CREDITS_EXPIRE_AT"])
            if cutoff<=time.time() or not configured():
                return None
        raw=env["VISITOR_SIGNING_KEY"]
        if not re.fullmatch("[a-f0-9]{64}",raw):
            return None
        invites=tuple(filter(None,env.get("INVITE_DIGESTS","").split(",")))
        if any(not re.fullmatch("[a-f0-9]{64}",v) for v in invites):
            return None
        limits=Limits(investigation=int(env["CASE_EXECUTIONS"]),session=int(env["INVITE_EXECUTIONS"]),
                      application=int(env["GLOBAL_EXECUTIONS"]),concurrency=2,
                      per_minute=int(env.get("RUNS_PER_MINUTE","4")))
        stage=env.get("PILOT_STAGE","invite")
        if mode=="on":
            if stage=="invite":
                if len(invites)!=1 or limits.investigation>5 or "," in env["INVITE_DIGESTS"]:
                    return None
            elif stage!="limited" or invites or limits.investigation>5:
                return None
        connect=postgres(env["PILOT_DATABASE_HOST"],env["PILOT_DATABASE_PASSWORD"],
                         env.get("PILOT_DATABASE_NAME","offercheck"))
        return Pilot(connect,bytes.fromhex(raw),limits,invites,cutoff=cutoff,stage=stage)
    except Exception:
        return None  # no secrets or driver diagnostics in logs


class Pilot:
    def __init__(self,connect,key,limits,invites=(),*,cutoff=None,stage=None):
        self.stage=stage
        self.cutoff=cutoff
        self.connect,self.key,self.limits,self.invites=connect,key,limits,invites
        # Refuse a new signing key against an existing ledger. Otherwise previously
        # blocked request fingerprints and consumed invitations would no longer match.
        self.tag=hashlib.sha256(key.hex().encode()).hexdigest()

    def digest(self,value):
        return hmac.digest(self.key,value.encode(),"sha256").hex()

    def identify(self,cookie,code=""):
        identity,_,signature=cookie.partition(".")
        if code:
            candidate=hashlib.sha256(code.encode()).hexdigest()
            if not any(hmac.compare_digest(candidate,d) for d in self.invites):
                raise Denied(403)
            identity="i"+candidate
        elif not (re.fullmatch("[ai][a-f0-9]{64}",identity) and signature.isascii()
                  and hmac.compare_digest(signature,self.digest("cookie:"+identity))
                  and (identity[0]=="a" or identity[1:] in self.invites)):
            raise Denied(403)
        token=identity+"."+self.digest("cookie:"+identity)
        return Visitor(self,self.digest("visitor:"+identity),identity.startswith("i")),token

    def anonymous(self):
        identity="a"+secrets.token_hex(32)
        return self.identify(identity+"."+self.digest("cookie:"+identity))

    @contextmanager
    def transaction(self):
        try:
            with self.connect() as db:
                def query(sql,args=()):
                    return db.execute(sql.replace("?","%s"),args)
                row=query("""SELECT ceiling,trial,enabled,expires,
                    CAST(EXTRACT(EPOCH FROM clock_timestamp()) AS BIGINT)
                    FROM policy WHERE id=1 AND key_tag=? FOR UPDATE""",(self.tag,)).fetchone()
                if not row:
                    raise ValueError
                if self.cutoff is not None:
                    ceiling,trial,enabled,expires,now=row
                    # The operator and the database must agree on the rollout stage.
                    if self.stage=="invite" and trial!=0:
                        enabled=0
                    if self.stage=="limited" and (not 0<trial<=5 or not query(
                            """SELECT 1 FROM runs WHERE invited=1 AND active=0 AND held=0
                               AND EXISTS(SELECT 1 FROM calls WHERE run=runs.id AND stage='execute' AND done=1)"""
                            ).fetchone()):
                        enabled=0
                    row=(ceiling,trial,enabled,min(expires,self.cutoff),now)
                yield query,row
        except Denied:
            raise
        except Exception:
            raise sqlite3.OperationalError("Hosted accounting unavailable") from None


class Visitor:
    def __init__(self,pilot,session,invited):
        self.pilot,self.session,self.invited=pilot,session,invited
        self.limits=pilot.limits
        self.lock=threading.Lock()
        self._state=threading.local()

    @contextmanager
    def transaction(self,*,closing=False):
        with self.pilot.transaction() as (query,policy):
            _,_,enabled,expires,now=policy
            if not closing and (not enabled or now>=expires):
                raise Denied(403)
            self._state.policy=policy
            try:
                yield query
            finally:
                del self._state.policy

    def snapshot(self,q):
        ceiling,trial,enabled,expires,now=self._state.policy
        ceiling=min(ceiling,self.limits.application)
        def usage(condition,args=()):
            return q("""SELECT COALESCE(SUM(held),0),COUNT(*),MAX(started),
                     CAST(COALESCE(SUM((SELECT COUNT(*) FROM calls WHERE run=runs.id
                     AND stage='execute')),0) AS BIGINT) FROM runs WHERE """+condition,args).fetchone()
        held,total_runs,_,spent=usage("1=1")
        personal,count,last,used=usage("session=?",(self.session,))
        available=max(0,ceiling-held-spent)
        allowance=self.limits.session if self.invited else self.limits.investigation
        left=max(0,allowance-personal-used)
        blocked=False
        if not self.invited:
            reserved,admissions,_,attempts=usage("invited=0")
            if self.pilot.stage=="limited":
                # Cookie resets and search-only failures must not create endless runs.
                searches=q("""SELECT COUNT(*) FROM calls JOIN runs ON runs.id=calls.run
                              WHERE invited=0 AND stage='search'""").fetchone()[0]
                active=q("SELECT COUNT(*) FROM runs WHERE active=1").fetchone()[0]
                unresolved=q("SELECT COUNT(*) FROM calls WHERE stage='execute' AND done=0").fetchone()[0]
                blocked=bool(active or unresolved)
                if admissions>=trial:
                    left=0
                left=min(left,max(0,trial-searches))
            left=0 if count else min(left,max(0,trial-reserved-attempts))
        reason="ready"
        if not enabled or now>=expires:
            reason="paused"
        elif self.pilot.stage=="invite" and total_runs:
            # The policy row lock serializes this count with the admission insert.
            reason="spent"
        elif self.pilot.stage=="invite" and not self.invited:
            reason="invite_required"
        elif blocked:
            reason="reserved"
        elif not min(left,available):
            reason="reserved" if held else "budget"
        elif q("SELECT COUNT(*) FROM runs WHERE active=1").fetchone()[0]>=self.limits.concurrency:
            reason="reserved"
        elif (last is not None and last>now-60) or q(
                "SELECT COUNT(*) FROM runs WHERE started>?",(now-60,)).fetchone()[0]>=self.limits.per_minute:
            reason="rate"
        return dict(remaining=min(left,available) if reason=="ready" else 0,availability=reason,
                    access="invitation" if self.invited else "trial",reserved=held,
                    application_remaining=available,application_limit=ceiling)

    def status(self):
        with self.transaction(closing=True) as q:
            return self.snapshot(q)

    def begin(self,request_id,fields,approved_limit):
        canonical={k:" ".join(v.casefold().split()) for k,v in fields.items()}
        digest=self.pilot.digest
        scope=digest("scope:"+json.dumps(canonical,sort_keys=True))
        key=digest("request:"+request_id)
        with self.transaction() as q:
            now=self._state.policy[-1]
            if q("""SELECT 1 FROM runs WHERE id=? OR (scope=? AND (active=1 OR started>?
                  OR EXISTS(SELECT 1 FROM calls WHERE run=runs.id AND stage='execute' AND done=0)))""",
                  (key,scope,now-60)).fetchone():
                raise Denied(409)
            status=self.snapshot(q)
            if (status["availability"]=="rate" or q("SELECT COUNT(*) FROM runs WHERE active=1").fetchone()[0]
                    >=self.limits.concurrency):
                raise Denied(429)
            held=min(status["remaining"],self.limits.investigation,approved_limit)
            if not held:
                raise Denied(403)
            q("INSERT INTO runs VALUES(?,?,?,?,?,1,?)",(key,scope,self.session,now,held,int(self.invited)))
        return HostedPermit(self,key,held)


class HostedPermit(Permit):
    def settlement(self):
        return self.ledger.transaction(closing=True)

    def dispatch(self,provider,stage,fingerprint=None):
        if stage in ("initialize","notifications/initialized"):
            # A pause must also stop initialization before the next MCP write.
            self.check()
            with self.ledger.transaction():
                self.check()
        if fingerprint:
            fingerprint=self.ledger.pilot.digest("dispatch:"+fingerprint)
        super().dispatch(provider,stage,fingerprint)
        self.check()
        cutoff=self.ledger.pilot.cutoff
        if cutoff is not None and time.time()>=cutoff:
            raise Denied(403)
        if provider in self.stopped:
            raise Denied(409)
