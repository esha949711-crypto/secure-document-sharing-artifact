import hmac
import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

APP_NAME = "SecureShare API"
DB_PATH = Path(os.getenv("DATABASE_PATH", "./data/secureshare.db"))
API_TOKEN = os.getenv("SECURESHARE_API_TOKEN", "")
MAX_PACKAGE_BYTES = int(os.getenv("MAX_PACKAGE_BYTES", str(25 * 1024 * 1024)))

app = FastAPI(
    title=APP_NAME,
    description="Stores and serves end-to-end encrypted SDSP packages. Plaintext and private keys stay client-side.",
    version="1.0.0",
)

origins = [x.strip() for x in os.getenv(
    "FRONTEND_ORIGINS",
    "https://esha949711-crypto.github.io,http://localhost:5500,http://127.0.0.1:5500",
).split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def connect_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


@app.on_event("startup")
def initialize_database() -> None:
    with connect_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS packages (
                id TEXT PRIMARY KEY,
                package_json TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()


def require_token(authorization: str | None = Header(default=None)) -> None:
    if not API_TOKEN:
        raise HTTPException(status_code=503, detail="Backend API token is not configured.")
    supplied = authorization or ""
    expected = f"Bearer {API_TOKEN}"
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API token.")


class PackageUpload(BaseModel):
    package: dict[str, Any] = Field(...)


def validate_package(package: dict[str, Any]) -> str:
    required = ("format", "version", "header", "nonce", "ciphertext", "tag", "wrappedKey")
    if package.get("format") != "SDSP" or package.get("version") != 1:
        raise HTTPException(status_code=422, detail="Unsupported package format or version.")
    if any(not isinstance(package.get(key), str) for key in required[2:]):
        raise HTTPException(status_code=422, detail="Package fields are missing or invalid.")
    try:
        header = json.loads(package["header"])
    except (TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=422, detail="Package header is not valid JSON.")
    if not isinstance(header, dict):
        raise HTTPException(status_code=422, detail="Package header must contain a JSON object.")
    serialized = json.dumps(package, separators=(",", ":"), ensure_ascii=False)
    size = len(serialized.encode("utf-8"))
    if size > MAX_PACKAGE_BYTES:
        raise HTTPException(status_code=413, detail=f"Package exceeds the {MAX_PACKAGE_BYTES // (1024 * 1024)} MB limit.")
    return serialized


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": APP_NAME, "storage": "sqlite"}


@app.post("/api/packages", dependencies=[Depends(require_token)], status_code=201)
def save_package(payload: PackageUpload) -> dict[str, Any]:
    serialized = validate_package(payload.package)
    package_id = uuid.uuid4().hex
    size = len(serialized.encode("utf-8"))
    created_at = datetime.now(timezone.utc).isoformat()
    try:
        with connect_db() as conn:
            conn.execute(
                "INSERT INTO packages (id, package_json, size_bytes, created_at) VALUES (?, ?, ?, ?)",
                (package_id, serialized, size, created_at),
            )
            conn.commit()
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Could not save encrypted package.")
    return {"id": package_id, "size_bytes": size, "created_at": created_at, "status": "stored"}


@app.get("/api/packages/{package_id}", dependencies=[Depends(require_token)])
def get_package(package_id: str) -> dict[str, Any]:
    if len(package_id) != 32 or not all(c in "0123456789abcdef" for c in package_id):
        raise HTTPException(status_code=404, detail="Package not found.")
    with connect_db() as conn:
        row = conn.execute(
            "SELECT package_json, size_bytes, created_at FROM packages WHERE id = ?",
            (package_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Package not found.")
    return {
        "id": package_id,
        "package": json.loads(row["package_json"]),
        "size_bytes": row["size_bytes"],
        "created_at": row["created_at"],
    }


@app.get("/api/packages", dependencies=[Depends(require_token)])
def list_packages(limit: int = 20) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    with connect_db() as conn:
        rows = conn.execute(
            "SELECT id, size_bytes, created_at FROM packages ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return {"items": [dict(row) for row in rows]}
