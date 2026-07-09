from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.campaigns.views import router
from app.keitaro.client import keitaro_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    await keitaro_client.start()

    yield

    await keitaro_client.stop()



fastapi_app = FastAPI(lifespan=lifespan)

templates = Jinja2Templates(directory="app/templates")

fastapi_app.mount("/static", StaticFiles(directory="app/static"), name="static")
fastapi_app.include_router(router=router, prefix="/api/v1")


@fastapi_app.get("/campaigns/create")
async def campaign_create_page(request: Request):
    return templates.TemplateResponse(request, "campaign_create.html")


@fastapi_app.get("/campaigns/{id}/streams")
async def campaign_streams_page(request: Request, id: int):
    return templates.TemplateResponse(request, "campaign_streams.html", {"id": id})
