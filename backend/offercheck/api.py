"""Local single-user API. Stream via fetch POST, never put claims in URLs."""
import asyncio
import json
import sys
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .assessment import EMPLOYERS, ROLES, domain_ascii, public_fields
from . import ingestion, context
from .providers import Demo, Live
from .workflow import Investigation

HOST = "127.0.0.1:8000"


class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    company: str = Field(min_length=1, max_length=100)
    title: str = Field(max_length=120)
    confirmed: dict[str, str] | None = None
    domain: str = Field(default="", max_length=253)
    reference: str = Field(default="", pattern=r"^(?:[A-Za-z0-9][A-Za-z0-9-]{2,30})?$")
    message: str = Field(default="", max_length=8000)
    historical: bool = False
    mode: Literal["synthetic", "live"] = "synthetic"

    @field_validator("company","title","reference","domain", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("domain")
    @classmethod
    def valid_domain(cls, value):
        if not value:
            return ""
        try:
            result = domain_ascii(value)
            result.encode("ascii").decode("idna")
            return result
        except UnicodeError:
            raise ValueError("Invalid domain") from None


class InputText(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(max_length=8000)


def error(code):
    return JSONResponse({"error": "Request rejected"}, status_code=code)


class Boundary:
    """Enforce a small body before parsing, including chunked uploads."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        headers = request.headers
        if (headers.getlist("host") != [HOST] or scope["query_string"] or
                headers.getlist("origin") not in ([], ["http://" + HOST])):
            return await error(403)(scope, receive, send)
        if scope["method"] == "POST":
            image = scope["path"] == "/ocr"
            valid_types = ("image/png", "image/jpeg") if image else ("application/json",)
            if (headers.getlist("content-type") not in [[t] for t in valid_types] or
                    headers.getlist("x-offercheck") != ["1"]):
                return await error(415)(scope, receive, send)
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > (ingestion.MAX_IMAGE if image else 32768):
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


def create_app(live=False, contextual=False):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    app.add_middleware(Boundary)
    lock = asyncio.Lock()
    live_used = False

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error(422)

    # Serve only these named files. Never expose the project or a client-selected path.
    ui = Path(__file__).resolve().parents[2] / "frontend" / "src"

    def asset(name, mime):
        path = ui / name
        if path.resolve() != path:
            return error(404)
        return Response(path.read_bytes(), media_type=mime, headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; "
                                       "connect-src 'self'; img-src 'self'; base-uri 'none'; "
                                       "form-action 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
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

    @app.post("/ocr")
    async def ocr(request: Request):
        if not ingestion.available():
            return error(503)
        if vision_lock.locked():
            return error(429)
        async with vision_lock:
            try:
                text = await asyncio.to_thread(ingestion.recognize, await request.body())
            except ingestion.VisionUnavailable:
                return error(503)
            except Exception:
                return error(422)
        return JSONResponse({"message": text}, headers=private)

    @app.post("/preview")
    async def preview(offer: Offer):
        try:
            fields = public_fields(offer.company, offer.title)
        except ValueError:
            return error(422)
        return JSONResponse(fields, headers=private)

    @app.get("/health")
    async def health():
        return JSONResponse({"ready": True, "ocr": ingestion.available(), "live_available": live and not live_used,
                             "companies": [e.brand for e in EMPLOYERS], "roles": ROLES},
                            headers={"Cache-Control": "no-store"})

    @app.post("/investigate")
    async def investigate(offer: Offer):
        nonlocal live_used
        if lock.locked():
            return error(429)
        if offer.mode == "live":
            if not live or live_used:
                return error(403)
            try:
                if offer.confirmed != public_fields(offer.company, "" if offer.historical or context.dated_message(offer.message) else offer.title):
                    return error(422)
            except ValueError:
                return error(422)
            live_used = True
            gateway = Live()
        else:
            offer.confirmed = None
            gateway = Demo()

        async def stream():
            async with lock:
                queue = asyncio.Queue()

                async def produce():
                    try:
                        agent = Investigation(gateway, queue.put_nowait)
                        result = await agent.run(**offer.model_dump(exclude={"mode"}))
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

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return app


if __name__ == "__main__":
    import uvicorn
    if sys.argv[1:] not in ([], ["--live-free-credits"]):
        sys.exit("Expected no arguments or --live-free-credits")
    uvicorn.run(create_app(bool(sys.argv[1:]), contextual=True), host="127.0.0.1", port=8000,
                access_log=False, proxy_headers=False, log_level="critical")
