from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接
from app.modules import 同票核证, 析钉栈

api = APIRouter()


class 窗体(BaseModel):
    条数: int = Field(default=3, ge=1, le=8)
    名键: str = "svc.local"
    现在: float | None = None


class 核证窗体(BaseModel):
    # 同核号禁止运营手填：接口只收名键/票号，不收证号
    名键: str = "attest.ok"
    票号: str = ""


def _run(fn, *a, **kw):
    c = 连接()
    try:
        return fn(c, *a, **kw)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.get("/api/健康")
def 健康():
    return {"ok": True, "名": "析钉"}


@api.get("/api/情概况")
def 情概况():
    return _run(析钉栈.情概况)


@api.get("/api/列表/{name}")
def 列表(name: str):
    return _run(析钉栈.列表, name)


@api.post("/api/清场归零")
def 清场归零():
    return _run(析钉栈.清场归零)


@api.post("/api/灌一撮问询")
def 灌一撮问询(body: 窗体):
    return _run(析钉栈.灌一撮问询, body.条数)


@api.post("/api/扫废到期")
def 扫废到期(body: 窗体):
    return _run(析钉栈.扫废到期, body.现在)


@api.post("/api/权威刷新回填")
def 权威刷新回填(body: 窗体):
    return _run(析钉栈.权威刷新回填, body.名键)


@api.post("/api/半截回填")
def 半截回填(body: 窗体):
    return _run(析钉栈.半截回填, body.名键)


@api.get("/api/析核对")
def 析核对():
    return _run(析钉栈.析核对)


@api.post("/api/同票核证/灌种")
def 同票灌种():
    return _run(同票核证.灌种)


@api.post("/api/同票核证/开票")
def 同票开票(body: 核证窗体):
    return _run(同票核证.开票, body.名键)


@api.post("/api/同票核证/核对提交")
def 同票核对提交(body: 核证窗体):
    return _run(同票核证.核对提交, body.票号)


@api.get("/api/同票核证/点验/{ticket}")
def 同票点验(ticket: str):
    return _run(同票核证.点验, ticket)


@api.get("/api/同票核证/列表")
def 同票列表():
    return _run(同票核证.列表)
