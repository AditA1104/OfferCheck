"""Local single-user API. Stream via fetch POST, never put claims in URLs."""
import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .assessment import EMPLOYERS, ROLES
from .case import ReviewedCase
from .assessment import research_fields
from . import ingestion, context
from .providers import Demo, Live, Local
from .pilot import COOKIE
from .usage import Denied, Ledger, Limits, storage, ledger_error
from .workflow import Investigation
from .scenarios import SAMPLES

HOST = "127.0.0.1:8000"


class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    company: str = Field(max_length=100)
    title: str = ""
    approved_limit: int | None = Field(default=None,ge=1,le=12)
    confirmed: dict[str, str] | None = None
    domain: str = ""
    reference: str = ""
    message: str = Field(default="", max_length=8000)
    historical: bool = False
    suggestions: list[dict[str, str]] = Field(default_factory=list, max_length=11)
    mode: Literal["synthetic", "live", "local"] = "local"
    request_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @field_validator("company","title","reference","domain", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value

    def reviewed(self):
        return ReviewedCase.read(self.company,self.title,self.domain,self.reference,self.message)


class InputText(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(max_length=8000)


def error(code):
    return JSONResponse({"error": "Request rejected"}, status_code=code)


class Boundary:
    """Enforce a small body before parsing, including chunked uploads."""
    def __init__(self, app, hosted_host=None, pilot=False):
        self.pilot = pilot
        self.app = app
        self.hosted_host = hosted_host

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        headers = request.headers
        host=self.hosted_host or HOST
        origins=headers.getlist("origin")
        expected=("https://" if self.hosted_host else "http://")+host
        health=self.hosted_host and scope["method"]=="GET" and scope["path"]=="/health"
        if self.hosted_host and (scope["path"] in ("/ocr","/pdf") or (not self.pilot and scope["path"]=="/preview")):
            return await error(404)(scope,receive,send)
        if ((not health and headers.getlist("host") != [host]) or scope["query_string"] or
                origins not in ([], [expected]) or
                (self.hosted_host and scope["method"]=="POST" and origins!=[expected])):
            return await error(403)(scope, receive, send)
        if scope["method"] == "POST":
            image = scope["path"] == "/ocr"
            pdf = scope["path"] == "/pdf"
            valid_types = ("image/png", "image/jpeg") if image else (
                ("application/pdf",) if pdf else ("application/json",))
            if (headers.getlist("content-type") not in [[t] for t in valid_types] or
                    headers.getlist("x-offercheck") != ["1"]):
                return await error(415)(scope, receive, send)
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > (ingestion.MAX_IMAGE if image or pdf else 32768):
                    return await error(413)(scope, receive, send)
                data.extend(chunk)
            original = receive
            sent = False

            async def replay():
                nonlocal sent
                if sent:
                    return await original()
                sent = True
                return {"type": "http.request", "body": bytes(data), "more_body": False}
            receive = replay
        await self.app(scope, receive, send)


async def admit(visitor,offer,expected):
    # Cancelling an awaiting coroutine does not stop a synchronous database commit.
    # Keep ownership until admission settles, then release only the unused hold.
    task=asyncio.create_task(asyncio.to_thread(visitor.begin,offer.request_id,expected,offer.approved_limit))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            permit=await task
            await asyncio.to_thread(permit.finish)
        except (Denied,sqlite3.Error):
            pass  # ambiguous commits stay blocked
        raise


class Stream(StreamingResponse):
    """Release admission even if sending the response headers fails."""
    async def __call__(self, scope, receive, send):
        async def disconnected():
            while (await receive())["type"] != "http.disconnect":
                pass

        # Watch even during a long stage with no SSE writes.
        watcher = asyncio.create_task(disconnected())
        sender = asyncio.create_task(self.stream_response(send))
        try:
            done, _ = await asyncio.wait((watcher,sender), return_when=asyncio.FIRST_COMPLETED)
            if sender in done:
                await sender
        finally:
            watcher.cancel()
            sender.cancel()
            await asyncio.gather(watcher, sender, return_exceptions=True)
            try:
                await self.body_iterator.aclose()
            finally:
                await self.release()


def create_app(live=False, contextual=False, *, limits=Limits(), ledger=None, fixtures=False, approve_ceiling=False, hosted_host=None, pilot=None, pilot_reason="configuration"):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    if hosted_host is not None and (not hosted_host or live or contextual or ledger is not None or fixtures):
        raise ValueError("Hosted mode requires the dedicated pilot adapter")
    if pilot and (not hosted_host or pilot.cutoff==0):
        raise ValueError("Hosted pilot requires a hosted origin")
    app.add_middleware(Boundary,hosted_host=hosted_host,pilot=bool(pilot))
    if ledger is not None:
        limits = ledger.limits
    if live and fixtures:
        raise ValueError("Fixtures cannot be enabled in live mode")
    disabled_reason = pilot_reason if hosted_host else "configuration"
    if live and ledger is None:
        try:
            ledger = Ledger(limits, storage(), approve_ceiling=approve_ceiling)
        except (sqlite3.Error, OSError) as exc:
            live = False
            disabled_reason = ledger_error(exc)
    active = 0
    admitting = 0
    access_slots = asyncio.Semaphore(3)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error(422)

    # Serve only these named files. Never expose the project or a client-selected path.
    ui = Path(__file__).resolve().parents[2] / "frontend" / "src"

    def asset(name, mime):
        path = ui / name
        if path.resolve() != path:
            return error(404)
        data=path.read_bytes()
        if hosted_host and name=="index.html":
            from .hosted import public_page
            data=public_page(data.decode(),bool(pilot)).encode()
        return Response(data, media_type=mime, headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; "
                                       "connect-src 'self'; img-src 'self'; base-uri 'none'; "
                                       "form-action 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "same-origin" if hosted_host else "no-referrer",
            "Cache-Control": "no-store",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        })

    @app.get("/")
    async def home():
        return asset("index.html", "text/html")

    @app.get("/dashboard.css")
    async def styles():
        return asset("dashboard.css", "text/css")

    @app.get("/dashboard.js")
    async def script():
        return asset("dashboard.js", "text/javascript")

    private = {"Cache-Control": "no-store"}
    vision_lock = asyncio.Lock()
    model_lock = asyncio.Lock()

    @app.post("/extract")
    async def extract(body: InputText):
        result = ingestion.extract(body.message)
        rows = None
        if contextual and not model_lock.locked() and len(body.message.strip()) >= 20:
            async with model_lock:
                rows = await asyncio.to_thread(context.model_rows, body.message)
        return JSONResponse(context.enrich(body.message, result, rows), headers=private)

    @app.post("/pdf")
    @app.post("/ocr")
    async def ocr(request: Request):
        pdf = request.url.path == "/pdf"
        if not (ingestion.pdf_available() if pdf else ingestion.available()):
            return error(503)
        if vision_lock.locked():
            return error(429)
        async with vision_lock:
            try:
                text = await asyncio.to_thread(ingestion.pdf_text if pdf else ingestion.recognize, await request.body())
            except ingestion.VisionUnavailable:
                return error(503)
            except Exception:
                return error(422)
        return JSONResponse({"message": text}, headers=private)

    @app.post("/preview")
    async def preview(offer: Offer):
        try:
            case = offer.reviewed()
            if offer.company and not case.company:
                return error(422)
            fields = research_fields(case.company, case.title, offer.message,
                                     offer.historical or context.dated_message(offer.message),info=case.info)
        except ValueError:
            return error(422)
        return JSONResponse(fields, headers=private)

    @app.get("/health")
    async def health():
        try:
            usage = ledger.status() if live else None
        except sqlite3.Error as exc:
            usage = None
            failure = ledger_error(exc)
        remaining = usage["remaining"] if usage else 0
        return JSONResponse({"ready": True, "pilot":bool(pilot), "hosted": bool(hosted_host), "ocr": not hosted_host and ingestion.available(), "pdf": not hosted_host and ingestion.pdf_available(),
                             "samples": SAMPLES, "live_available": remaining > 0, "usage": usage,
                             "execution_limit": pilot.limits.investigation if pilot else limits.investigation,
                             "availability": ("ready" if remaining else disabled_reason if not live else
                                              failure if not usage else "reserved" if usage["reserved"] else "budget"),
                             "companies": [e.brand for e in EMPLOYERS], "roles": ROLES},
                            headers={"Cache-Control": "no-store"})

    if pilot:
        @app.post("/access")
        async def access(request: Request, body: dict):
            cookie=request.cookies.get(COOKIE,"")
            if set(body)=={"verify"} and body["verify"] in ("trial","invitation"):
                try:
                    visitor,_=pilot.identify(cookie)
                except Denied:
                    return error(403)
                if visitor.invited != (body["verify"]=="invitation"):
                    return error(403)
                return Response(status_code=204,headers=private)
            code=body.get("code","")
            if set(body)-{"code"} or not isinstance(code,str) or len(code)>128:
                return error(422)
            try:
                visitor,token=pilot.identify(cookie,code)
            except Denied:
                if code:
                    return error(403)
                visitor,token=pilot.anonymous()
            if access_slots.locked():
                return error(429)
            try:
                async with access_slots:
                    usage=await asyncio.to_thread(visitor.status)
            except sqlite3.Error:
                return error(503)
            reply=JSONResponse(dict(usage=usage,execution_limit=pilot.limits.investigation,
                                    invitations=bool(pilot.invites),verify_cookie=cookie!=token),headers=private)
            if cookie!=token:
                reply.set_cookie(COOKIE,token,secure=True,httponly=True,samesite="strict",
                                 path="/",max_age=30*86400)
            return reply

    @app.post("/investigate")
    async def investigate(offer: Offer, request: Request):
        nonlocal active, admitting
        permit = None
        if active + admitting >= limits.concurrency:
            return error(429)
        if not offer.company and not offer.message.strip():
            return error(422)
        if offer.mode == "live":
            if not (live or pilot):
                return error(403)
            try:
                dated = offer.historical or context.dated_message(offer.message)
                case = offer.reviewed()
                expected = research_fields(case.company, case.title, offer.message, dated,
                                           bool(offer.confirmed and "partner" in offer.confirmed),info=case.info)
                if offer.confirmed and "year" in offer.confirmed:
                    expected["year"] = context.archive_year(offer.message)
                if offer.confirmed != expected:
                    return error(422)
            except ValueError:
                return error(422)
            if not offer.request_id:
                return error(422)
            try:
                if pilot:
                    if not offer.approved_limit:
                        return error(422)
                    visitor,_=pilot.identify(request.cookies.get(COOKIE,""))
                    if admitting >= pilot.limits.concurrency:
                        return error(429)
                    admitting+=1
                    try:
                        permit=await admit(visitor,offer,expected)
                    finally:
                        admitting-=1
                else:
                    permit=ledger.begin(offer.request_id,expected)
            except Denied as exc:
                return error(exc.args[0])
            except sqlite3.Error as exc:
                return JSONResponse({"reason":ledger_error(exc)}, status_code=503, headers=private)
            gateway = Live(permit)
        else:
            if offer.mode == "synthetic" and not fixtures:
                return error(403)
            offer.confirmed = None
            gateway = Demo() if offer.mode == "synthetic" else Local()

        active += 1

        async def release():
            nonlocal active
            active -= 1
            if permit and not permit.closed.is_set():
                try:
                    await asyncio.to_thread(permit.finish)
                except sqlite3.Error:
                    pass  # Outstanding holds remain unavailable on storage failure.

        async def stream():
            queue = asyncio.Queue()

            async def produce():
                try:
                    agent = Investigation(gateway, queue.put_nowait, seconds=limits.seconds, budget=permit.budget if permit else limits.investigation)
                    result = await agent.run(**offer.model_dump(exclude={"mode", "request_id", "approved_limit"}))
                    if hosted_host:
                        result["hosted"]=True
                    if hosted_host and not permit:
                        result["summary"]=result["summary"].replace("Local analysis only.","Hosted rules analysis.")
                        result["providers"]={p:"Skipped for this rules-only report." for p in result["providers"]}
                    if permit:
                        try:
                            result["usage"] = await asyncio.to_thread(permit.finish)
                        except sqlite3.Error as exc:
                            result["accounting_error"] = ledger_error(exc)
                        result["local_only"] = not agent.completed
                    else:
                        result["local_only"] = gateway.mode == "local"
                    queue.put_nowait({"stage": "report", **result})
                except Exception:
                    queue.put_nowait({"stage": "failed", "mode": gateway.mode})
                finally:
                    queue.put_nowait(None)

            task = asyncio.create_task(produce())
            try:
                while (event := await queue.get()) is not None:
                    yield "data: " + json.dumps(event) + "\n\n"
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        response = Stream(stream(), media_type="text/event-stream",
                          headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        response.release = release
        return response

    return app


if __name__ == "__main__":
    import uvicorn
    import argparse
    from .mcp import configured
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--live-free-credits", action="store_true")
    for name, default in vars(Limits()).items():
        parser.add_argument("--" + name.replace("_", "-"), type=int, default=default)
    parser.add_argument("--approve-application-ceiling", type=int)
    options = vars(parser.parse_args())
    approved = options.pop("approve_application_ceiling")
    if approved is not None and (approved != options["application"] or not options["live_free_credits"]):
        parser.error("Explicit ceiling must match --application in live mode")
    enabled = options.pop("live_free_credits") and configured()
    try:
        limits = Limits(**options)
    except ValueError:
        parser.error("Invalid execution limit")
    uvicorn.run(create_app(enabled, contextual=True, limits=limits, approve_ceiling=approved is not None), host="127.0.0.1", port=8000,
                access_log=False, proxy_headers=False, log_level="critical")
