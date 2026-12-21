"""The FastAPI application: the pages, the API and the state they share."""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from models_access.protocols import ModelBackend
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from coderagent.config.loader import ConfigError, load_config, problems
from coderagent.config.schema import Config
from coderagent.core.session import SessionStore
from coderagent.ui.spinner import FRAMES
from coderagent.web.api import TOKEN_COOKIE, require_client, require_token, router
from coderagent.web.i18n import COOKIE, DEFAULT_LANGUAGE, LANGUAGES, STRINGS, Language, locale_of
from coderagent.web.layer import LayerService
from coderagent.web.sessions import SessionRegistry
from coderagent.web.skills_api import router as skills_router
from coderagent.web.theme import theme_of

TEMPLATES = Path(__file__).parent / "templates"

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "[::1]")
"""The hosts of the machine itself. Only the user of the machine reaches them."""


def available_languages() -> tuple[Language, ...]:
    """The languages that can be served: the strings of a language are there."""
    return tuple(language for language in LANGUAGES if language.code in STRINGS)


def create_app(
    config: Config,
    cwd: Path,
    *,
    store: SessionStore | None = None,
    model: ModelBackend | None = None,
    config_spec: list[str] | None = None,
    permission_mode: str | None = None,
    allowed_hosts: list[str] | None = None,
    token: str | None = None,
) -> FastAPI:
    """The web interface of the coding agent.

    `config` is the configuration the server started with. A new session reads
    the configuration files again, so what the user writes in the settings page
    is picked up by the sessions that come after it.

    `allowed_hosts` are the hosts the server answers to. Only the machine
    itself answers to the loopback: a page that points the browser at the
    agent through another name must not reach it.

    `token` is the word the browser has to know to write anything. The server
    makes one when it is not given one, and prints it in the address it shows.
    The word is remembered, so that the page in the browser keeps working when
    the server is started again.
    """
    cwd = Path(cwd)
    spec = list(config_spec or [])
    registry = SessionRegistry(config, cwd, store=store, model=model, permission_mode=permission_mode, config_spec=spec)
    layer = LayerService()
    """The page of the model layer: it runs while the page of it is open."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """The agent is gone: the service of the layer is gone with it."""
        yield
        layer.stop()

    app = FastAPI(title="coderagent", docs_url="/api/docs", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts or LOOPBACK_HOSTS))
    app.state.registry = registry
    app.state.cwd = cwd
    app.state.config = config
    app.state.config_spec = spec
    app.state.token = token or secrets.token_urlsafe(32)
    """The word that lets the browser write. Only the address of the server has it."""
    app.state.layer = layer
    """The page of the model layer: it runs while the page of it is open."""
    app.state.config_of = lambda: load_config(app.state.config_spec, cwd=cwd)
    app.include_router(router)
    app.include_router(skills_router)

    @app.exception_handler(ConfigError)
    async def bad_config(request: Request, error: ConfigError) -> JSONResponse:
        """A configuration that is wrong is the mistake of the user, not a fault of the server.

        Every page reads the configuration files again, so one broken file would
        make the whole interface fail with a traceback.
        """
        return JSONResponse(status_code=400, content={"detail": str(error)})

    @app.exception_handler(ValidationError)
    async def bad_values(request: Request, error: ValidationError) -> JSONResponse:
        """A value that the schema refuses is a mistake of the user, not a fault of the server."""
        return JSONResponse(status_code=400, content={"detail": problems(error)})

    @app.middleware("http")
    async def fresh_static(request: Request, call_next):
        """The browser must not keep an old script.

        Without a `Cache-Control` of its own the browser guesses how long a
        script is good for, and the page then runs the code of yesterday: a
        button that is on the page does nothing. The files are small and the
        server is on the machine of the user, so the browser may ask.
        """
        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    languages = available_languages()
    codes = [language.code for language in languages]
    templates = Jinja2Templates(directory=str(TEMPLATES))
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")

    def page(request: Request, name: str) -> Any:
        """A page in the language of the visitor."""
        language = locale_of(request, codes)
        response = templates.TemplateResponse(
            request,
            name,
            {
                "cwd": str(cwd),
                "language": language,
                "languages": languages,
                "path": request.url.path,
                "strings": STRINGS[language],
                "dots": list(FRAMES),
                "theme": theme_of(request),
                # the steps of a turn fold into one line each
                "dense": config.ui.dense,
                # the dots that say the agent is working: the same as in the terminal
            },
        )
        if request.query_params.get("token") == app.state.token:
            """The browser that opened the address of the server keeps the token.

            The cookie goes with every request of the browser afterwards, and
            it does not go with the request of a page somewhere else.
            """
            response.set_cookie(TOKEN_COOKIE, app.state.token, max_age=86400, samesite="lax", httponly=True)
        return response

    @app.get("/")
    def chat(request: Request):
        """The chat page."""
        return page(request, "chat.html")

    @app.get("/settings")
    def settings(request: Request):
        """The page where the permissions are configured and the model layer is looked at.

        The settings of a model are not written here: the layer keeps them in
        its own file, and its own page writes them.
        """
        return page(request, "settings.html")

    @app.get("/skills")
    def skills(request: Request):
        """The page where the skills are looked at and installed."""
        return page(request, "skills.html")

    @app.get("/models")
    def models(request: Request):
        """The page where the configurations of the model layer are chosen.

        The layer keeps them in a file of its own: this page says which one is
        in effect, and writes the choice there.
        """
        return page(request, "models.html")

    @app.post("/api/layer/open")
    def open_layer(request: Request, _: None = Depends(require_client)) -> dict[str, Any]:
        """The page of the model layer, in a tab of its own.

        The service of the layer starts here, and the word of the server goes
        with the address: the page writes the settings of the model, and only
        the browser that knows the word may do that.
        """
        request.app.state.layer.start()
        return {"url": f"/layer/?token={request.app.state.token}"}

    @app.api_route("/layer/{path:path}", methods=["GET", "POST"])
    async def layer_page(request: Request, path: str = "") -> Response:
        """The page of the model layer: the layer serves it, the agent passes it on."""
        if request.method == "POST":
            require_token(request)
        body = await request.body()
        answer = await run_in_threadpool(
            request.app.state.layer.proxy,
            request.method,
            path,
            request.url.query,
            body,
            request.headers.get("accept-language", ""),
        )
        if request.query_params.get("token") == request.app.state.token:
            """The browser that opened the address of the server keeps the token."""
            answer.set_cookie(TOKEN_COOKIE, request.app.state.token, max_age=86400, samesite="lax", httponly=True)
        return answer

    @app.get("/api/layer/ping")
    def layer_ping(request: Request) -> dict[str, Any]:
        """The page of the layer says that it is still there."""
        layer = request.app.state.layer
        layer.ping()
        return {"ok": True, "running": layer.server is not None}

    @app.get("/api/i18n/{language}")
    def strings_of(language: str):
        """The strings of a language, for a browser that switches without a reload."""
        if language not in codes:
            raise HTTPException(status_code=404, detail="unknown language")
        return {"language": language, "strings": STRINGS[language]}

    @app.get("/lang/{language}")
    def set_language(language: str, request: Request):
        """The language the visitor chose, remembered in a cookie."""
        if language not in codes:
            language = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in codes else codes[0]
        target = request.query_params.get("next", "/")
        if not target.startswith("/") or target.startswith("//"):
            target = "/"
        response = RedirectResponse(target, status_code=303)
        response.set_cookie(COOKIE, language, max_age=31536000, samesite="lax")
        return response

    return app
