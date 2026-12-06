"""FastAPI application factory for DengueRadar PH."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.lifespan import lifespan


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_title,
        description=settings.app_description,
        version=settings.app_version,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix=settings.api_v1_prefix)

    # Serve built Vite/SPA frontend from frontend/dist when present;
    # otherwise fall back to Jinja2 dashboard if templates/ exists.
    if settings.frontend_dist_dir.exists():
        application.mount(
            "/",
            StaticFiles(directory=str(settings.frontend_dist_dir), html=True),
            name="frontend",
        )
    elif settings.templates_dir.exists() and (settings.templates_dir / "index.html").exists():
        if settings.static_dir.exists():
            application.mount(
                "/static",
                StaticFiles(directory=str(settings.static_dir)),
                name="static",
            )
        templates = Jinja2Templates(directory=str(settings.templates_dir))

        @application.get("/", response_class=HTMLResponse, include_in_schema=False)
        async def serve_dashboard(request: Request) -> HTMLResponse:
            return templates.TemplateResponse(request=request, name="index.html")

    return application


app = create_app()
