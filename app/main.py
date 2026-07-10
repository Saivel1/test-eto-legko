from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.campaigns.views import router
from app.database import engine
from app.keitaro.client import keitaro_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Starts the Keitaro client and tears down the DB engine around the app's lifetime.

    Args:
      app: The FastAPI application instance (unused, required by the
        lifespan protocol).

    Yields:
      Control back to FastAPI while the app is running.
    """
    await keitaro_client.start()

    yield

    await keitaro_client.stop()
    await engine.dispose()



fastapi_app = FastAPI(lifespan=lifespan)

templates = Jinja2Templates(directory="app/templates")

fastapi_app.mount("/static", StaticFiles(directory="app/static"), name="static")
fastapi_app.include_router(router=router, prefix="/api/v1")


@fastapi_app.exception_handler(httpx.HTTPStatusError)
async def keitaro_status_error_handler(request: Request, exc: httpx.HTTPStatusError):
    """Converts a Keitaro error response into a JSON response with `detail`.

    Args:
      request: The incoming request that triggered the Keitaro call.
      exc: The error raised by `response.raise_for_status()`.

    Returns:
      A `JSONResponse` mirroring Keitaro's status code, with a `detail`
      message extracted from its response body.
    """
    try:
        body = exc.response.json()
    except ValueError:
        body = exc.response.text

    message = body.get("message") or body.get("error") if isinstance(body, dict) else body

    return JSONResponse(
        status_code=exc.response.status_code,
        content={"detail": f"Keitaro error: {message or body}"},
    )


@fastapi_app.exception_handler(httpx.RequestError)
async def keitaro_request_error_handler(request: Request, exc: httpx.RequestError):
    """Converts a Keitaro connectivity failure into a 502 JSON response.

    Args:
      request: The incoming request that triggered the Keitaro call.
      exc: The connection/timeout error raised by httpx.

    Returns:
      A `JSONResponse` with status 502 and a `detail` message.
    """
    return JSONResponse(
        status_code=502,
        content={"detail": f"Keitaro is unreachable: {exc}"},
    )


@fastapi_app.get("/campaigns/create")
async def campaign_create_page(request: Request):
    """Renders the campaign creation form page.

    Args:
      request: The incoming request, passed through to the Jinja2 template.

    Returns:
      The rendered `campaign_create.html` page.
    """
    return templates.TemplateResponse(request, "campaign_create.html")


@fastapi_app.get("/campaigns/{id}/streams")
async def campaign_streams_page(request: Request, id: int):
    """Renders the streams/offers page for a single campaign.

    Args:
      request: The incoming request, passed through to the Jinja2 template.
      id: Keitaro campaign id, used by the page's client-side JS to fetch
        stream data.

    Returns:
      The rendered `campaign_streams.html` page.
    """
    return templates.TemplateResponse(request, "campaign_streams.html", {"id": id})
