import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from database import init_db
from mcp_server import mcp
from routers.upload import router as upload_router
from storage import LOCAL_STORAGE_PATH
from vector_store import ensure_index

_api_key = os.getenv("MCP_API_KEY", "")
_bearer = HTTPBearer(auto_error=False)


async def _require_bearer(
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> None:
    if not _api_key:
        return
    if credentials is None or credentials.credentials != _api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await ensure_index()
    LOCAL_STORAGE_PATH.mkdir(parents=True, exist_ok=True)
    (LOCAL_STORAGE_PATH / "images").mkdir(parents=True, exist_ok=True)
    # StreamableHTTP session manager must be started here when embedding in FastAPI
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Textbook MCP Server", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)

# ── Upload API ────────────────────────────────────────────────────────────────
app.include_router(upload_router, prefix="/api")

# ── Serve locally-stored images (dev mode without GCS) ───────────────────────
if not os.getenv("GCS_BUCKET"):
    uploads_dir = LOCAL_STORAGE_PATH
    uploads_dir.mkdir(parents=True, exist_ok=True)  # must exist before StaticFiles mounts
    (uploads_dir / "images").mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

# ── MCP Streamable HTTP server (clients connect to /mcp) ─────────────────────
app.mount("/mcp", mcp.streamable_http_app())


# ── Upload frontend (must come after all other mounts) ───────────────────────
@app.get("/", include_in_schema=False, dependencies=[Security(_require_bearer)])
async def serve_frontend():
    return FileResponse("static/index.html")


@app.get("/health")
async def health():
    return {"status": "ok"}
