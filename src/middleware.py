from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from src.core.database import SessionLocal
from src.core.security import decode_token
from src.db_tables import AuditLog

ALL_ROLES = {"reader", "extractor", "reviewer", "ontologist", "admin"}


def allowed_roles(path: str, method: str) -> set[str] | None:
    """返回可访问该路径的角色集合；None 表示无需登录。"""
    if not path.startswith("/api/"):
        return None
    if path in {"/api/health", "/api/auth/login", "/api/demo/health", "/api/demo/pipeline", "/api/demo/overview", "/api/demo/graph/full", "/api/demo/benchmark", "/api/demo/benchmark/method"} or path.startswith(("/api/demo/graph/fact/", "/api/demo/intervention/", "/api/demo/ontology/catalog", "/api/demo/ontology/bootstrap/", "/api/demo/ontology/labs", "/api/demo/business/databases", "/api/demo/uniview/", "/api/demo/corpus/ingestion/")):
        return None
    if path == "/api/auth/me":
        return ALL_ROLES
    if path.startswith("/api/graph/query") or path.startswith("/api/graph/overview"):
        return ALL_ROLES
    if path.startswith("/api/graph/neighborhood/") or path.startswith("/api/graph/entity/"):
        return ALL_ROLES
    if method == "GET" and (path == "/api/graph/triples" or path.startswith("/api/graph/triples/")):
        return ALL_ROLES
    if path.startswith("/api/graph/import") or path.startswith("/api/graph/export"):
        return {"extractor", "admin"}
    if path.startswith("/api/graph/"):
        return {"extractor", "admin"}
    if path.startswith("/api/pipeline/"):
        if "/undo" in path or "/all" in path or (method == "DELETE" and "/files" in path):
            return {"admin"}
        return {"extractor", "admin"}
    if path.startswith("/api/review/"):
        return {"reviewer", "admin"}
    if path.startswith("/api/ontology-change/"):
        if "/fact-review" in path:
            return {"reviewer", "admin"}
        if "/ontology-review" in path or "/monitor/run" in path:
            return {"ontologist", "admin"}
        return {"reviewer", "ontologist", "admin"}
    if method == "GET" and path.startswith("/api/ontology/resolve/"):
        return ALL_ROLES
    if method == "GET" and (
        path == "/api/ontology/workbench"
        or path.startswith("/api/ontology/workbench/versions/")
    ):
        return {"reviewer", "ontologist", "admin"}
    if method == "GET" and path in {
        "/api/ontology/resource-fields",
        "/api/ontology/resource-fields",
        "/api/ontology/browse",
        "/api/ontology/entities",
        "/api/ontology/search",
        "/api/ontology/tree",
    }:
        return ALL_ROLES
    if path.startswith("/api/ontology/") or path.startswith("/api/ontology-update/"):
        return {"ontologist", "admin"}
    if path.startswith("/api/release/"):
        return {"extractor", "admin"}
    if path.startswith("/api/db/") or path.startswith("/api/storage/"):
        return {"admin"}
    if path.startswith("/api/system/"):
        if "/mq/status" in path:
            return ALL_ROLES
        if "/deps" in path or "/summary" in path:
            return {"extractor", "reviewer", "ontologist", "admin"}
        return {"admin"}
    if path.startswith("/api/quality/"):
        return {"reviewer", "ontologist", "admin"}
    return ALL_ROLES


async def auth_middleware(request: Request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path
    roles = allowed_roles(path, request.method)
    if roles is None:
        return await call_next(request)

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return JSONResponse(status_code=401, content={"detail": "请先登录"})

    token = auth_header[7:]
    try:
        payload = decode_token(token)
    except Exception:
        return JSONResponse(status_code=401, content={"detail": "登录凭证无效或已过期"})

    role = payload.get("role", "reader")
    if role not in roles:
        return JSONResponse(status_code=403, content={"detail": "当前角色没有该操作权限"})

    request.state.user = {
        "id": payload.get("uid"),
        "username": payload.get("sub"),
        "role": role,
    }

    response = await call_next(request)

    if request.method in {"POST", "PUT", "DELETE"}:
        try:
            session = SessionLocal()
            session.add(AuditLog(
                user_id=payload.get("uid"),
                username=payload.get("sub"),
                role=role,
                method=request.method,
                path=path,
                status_code=response.status_code,
                client_ip=request.client.host if request.client else None,
            ))
            session.commit()
            session.close()
        except Exception:
            pass

    return response
