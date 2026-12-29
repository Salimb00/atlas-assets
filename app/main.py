"""REST API, role-based authorization and same-origin application hosting."""
import os
import time
from collections import defaultdict, deque
from threading import Lock
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from .models import Asset, AssetInput, Activity, Category, Status, LoginInput, User
from .repository import Repository, Conflict, NotFound
from .auth import Accounts, COOKIE, SESSION_SECONDS

BASE = Path(__file__).resolve().parent

def create_app(db_path: Path | None = None, seed: bool = True, demo: bool = False,
               secure_cookies: bool = False) -> FastAPI:
    path = db_path or Path(os.environ.get("ATLAS_DB", str(BASE.parent / "data" / ("atlas-demo.sqlite3" if demo else "atlas.sqlite3"))))
    repo = Repository(path)
    accounts = Accounts(path)
    attempts = defaultdict(deque)
    attempt_lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        repo.initialize(seed)
        accounts.initialize(demo)
        yield

    app = FastAPI(title="Atlas Assets API", version="2.0.0", lifespan=lifespan)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Conflict)
    async def conflict_handler(request: Request, exc: Conflict):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(NotFound)
    async def not_found_handler(request: Request, exc: NotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    def require_csrf_header(x_atlas_request: str | None = Header(default=None)):
        # Cross-site forms cannot set this header; cross-site fetch needs a CORS preflight.
        # No permissive CORS configuration is installed.
        if x_atlas_request != "1":
            raise HTTPException(403,"Missing Atlas request header.")

    def current_user(request: Request):
        user = accounts.current(request.cookies.get(COOKIE))
        if not user:
            raise HTTPException(401,"Sign in to continue.")
        return user

    def admin(user=Depends(current_user)):
        if user["role"] != "admin":
            raise HTTPException(403,"Administrator access is required.")
        return user

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/config")
    def config():
        return {"demo":demo}

    @app.post("/api/login", response_model=User, dependencies=[Depends(require_csrf_header)])
    def login(data: LoginInput, request: Request, response: Response):
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        # A local, single-process demonstration throttle; production requires shared rate limiting.
        with attempt_lock:
            for expired in list(attempts):
                if not attempts[expired] or now-attempts[expired][-1]>60:
                    attempts.pop(expired,None)
            queue = attempts[key]
            if len(queue)>=30:
                raise HTTPException(429,"Too many sign-in attempts. Try again in a minute.")
            queue.append(now)
        result = accounts.login(data.username,data.password)
        if not result:
            raise HTTPException(401,"Invalid username or password.")
        token,user = result
        accounts.logout(request.cookies.get(COOKIE))
        response.set_cookie(COOKIE,token,max_age=SESSION_SECONDS,httponly=True,
                            secure=secure_cookies,samesite="strict",path="/")
        return user

    @app.get("/api/me", response_model=User)
    def me(user=Depends(current_user)):
        return user

    @app.post("/api/logout", status_code=204, dependencies=[Depends(require_csrf_header)])
    def logout(request: Request):
        accounts.logout(request.cookies.get(COOKIE))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE,path="/",httponly=True,secure=secure_cookies,samesite="strict")
        return response

    @app.get("/api/assets", response_model=list[Asset], dependencies=[Depends(current_user)])
    def list_assets(q: str = Query(default="",max_length=120), status: Status | None = None, category: Category | None = None):
        return repo.list(q.strip(),status,category)

    @app.get("/api/assets/{asset_id}", response_model=Asset, dependencies=[Depends(current_user)])
    def get_asset(asset_id: int):
        return repo.get(asset_id)

    @app.post("/api/assets", response_model=Asset, status_code=201, dependencies=[Depends(require_csrf_header)])
    def create_asset(data: AssetInput, user=Depends(admin)):
        return repo.create(data,user["username"])

    @app.put("/api/assets/{asset_id}", response_model=Asset, dependencies=[Depends(require_csrf_header)])
    def update_asset(asset_id: int, data: AssetInput, user=Depends(admin)):
        return repo.update(asset_id,data,user["username"])

    @app.delete("/api/assets/{asset_id}", status_code=204, dependencies=[Depends(require_csrf_header)])
    def delete_asset(asset_id: int, user=Depends(admin)):
        repo.delete(asset_id,user["username"])
        return Response(status_code=204)

    @app.get("/api/activity", response_model=list[Activity], dependencies=[Depends(current_user)])
    def activity(limit: int = Query(default=100,ge=1,le=500)):
        return repo.activities(limit)

    @app.get("/", include_in_schema=False)
    def homepage():
        return FileResponse(BASE / "static" / "index.html")

    app.mount("/static",StaticFiles(directory=BASE/"static"),name="static")
    return app

demo_mode = os.environ.get("ATLAS_DEMO")=="1"
app = create_app(seed=demo_mode,demo=demo_mode,secure_cookies=os.environ.get("ATLAS_SECURE_COOKIES")=="1")
