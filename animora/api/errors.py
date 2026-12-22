"""One place that turns every failure into a safe, readable answer with a request id."""
from __future__ import annotations
import logging
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from .. import production, store
from ..audio.voice import VoiceError
from ..engines.comfy import ComfyError
from ..engines.edit import EditError
from ..story.importers import ImportProblem
from ..story.writer import WriterError
from .uploads import BadUpload

log = logging.getLogger("animora.errors")


class Bad(ValueError):
    """A request the user can correct; the text is shown as it is."""


def answer(request: Request, status: int, text: str, code: str, **more) -> JSONResponse:
    return JSONResponse({"error": text, "code": code, "request_id": getattr(request.state, "rid", ""), **more}, status)


def install(app: FastAPI) -> None:
    for kinds, status, code in (((Bad, ImportProblem, BadUpload, VoiceError, production.ProductionError), 400, "BAD_REQUEST"), ((WriterError, ComfyError, EditError), 503, "ENGINE"), ((store.NotFound,), 404, "NOT_FOUND"), ((store.Conflict,), 409, "CONFLICT")):
        for k in kinds:
            app.add_exception_handler(k, lambda q, e, s=status, c=code: answer(q, s, str(e), c))

    @app.exception_handler(RequestValidationError)
    async def invalid(q: Request, e: RequestValidationError):
        rows = [{"field": ".".join(str(x) for x in i["loc"][1:]), "message": i["msg"].removeprefix("Value error, ")} for i in e.errors()[:8]]
        first = rows[0] if rows else {"field": "", "message": "The request is not valid."}
        return answer(q, 400, f"{first['field'].split('.')[-1].replace('_', ' ').capitalize()}: {first['message']}" if first["field"] else first["message"], "INVALID", fields=rows)

    @app.exception_handler(HTTPException)
    async def http(q: Request, e: HTTPException):
        return answer(q, e.status_code, {404: "That address does not exist.", 405: "That action is not possible here."}.get(e.status_code, "The request could not be read."), "HTTP")

    @app.exception_handler(Exception)
    async def crash(q: Request, e: Exception):
        log.exception("request %s failed", getattr(q.state, "rid", ""))
        return answer(q, 500, "Something went wrong in Animora Studio. The details are in the log file.", "INTERNAL")
