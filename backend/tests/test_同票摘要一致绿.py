"""同票摘要一致绿：一致袋票核对通过，同票证只物化一条，四字段可点验。"""
import json
import sqlite3

import pytest

from app.db import 连接, 库路径, 预置目录
from app.modules import 析钉栈, 同票核证

夹具路径 = 预置目录 / "同票核证" / "正例袋" / "ticket_attest_ok.json"


def setup_function():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    析钉栈.初始化(c)
    析钉栈.清场归零(c)
    同票核证.初始化(c)
    c.close()


def test_一致袋核对通过且只物化一条():
    c = 连接()
    种 = 同票核证.灌种(c)
    票号 = 种["一致袋票号"]
    r = 同票核证.核对提交(c, 票号)
    assert r["ok"] and r["核对位"] == "通过"
    assert r["证号"] == f"{同票核证.前缀}-{票号}"
    # 同票证须含票号、名键、证号；析核对四字段可点验
    for 字段 in ("票号", "名键", "摘要指纹", "证号"):
        assert r[字段], f"缺字段:{字段}"
    条 = c.execute("SELECT * FROM 核证条 WHERE 票号=?", (票号,)).fetchall()
    assert len(条) == 1
    assert 条[0]["挂侧"] == "析核对"
    assert 条[0]["证号"] == r["证号"]
    c.close()


def test_点验四字段与夹具字节一致():
    夹具 = json.loads(夹具路径.read_text(encoding="utf-8"))
    c = 连接()
    种 = 同票核证.灌种(c)
    票号 = 种["一致袋票号"]
    同票核证.核对提交(c, 票号)
    v = 同票核证.点验(c, 票号)
    assert v["核对位"] == "通过"
    assert v["证号"] == f"{同票核证.前缀}-{票号}"
    # 字节摘要不得漂：模块摘要与夹具指纹逐字节一致
    assert 同票核证.摘要(夹具["权威应答"]) == 夹具["票摘要指纹"]
    assert v["摘要指纹"] == 夹具["票摘要指纹"]
    assert v["旁听"]["正格摘要"] == 夹具["票摘要指纹"]
    c.close()


def test_连点重核不增生证号():
    # 连点是连点，不是双线程对撞（对撞见 scripts/同票核对对撞.py）
    c = 连接()
    种 = 同票核证.灌种(c)
    票号 = 种["一致袋票号"]
    r1 = 同票核证.核对提交(c, 票号)
    r2 = 同票核证.核对提交(c, 票号)
    assert r1["ok"] and r2["ok"]
    # 核证徽与条号同源禁加减：连点不增生新证号
    assert r1["证号"] == r2["证号"]
    assert c.execute("SELECT COUNT(*) FROM 核证条 WHERE 票号=?", (票号,)).fetchone()[0] == 1
    c.close()


def test_两边各钉一份即错():
    c = 连接()
    种 = 同票核证.灌种(c)
    票号 = 种["一致袋票号"]
    同票核证.核对提交(c, 票号)
    # 已挂析核对侧，再往命中账行侧钉一份 → 唯一约束顶回
    with pytest.raises(sqlite3.IntegrityError):
        c.execute(
            "INSERT INTO 核证条(证号,票号,名键,摘要指纹,挂侧,时) VALUES(?,?,?,?,?,?)",
            ("同核-伪-1", 票号, "attest.ok", "x" * 16, "命中账", 0.0),
        )
    c.rollback()
    assert c.execute("SELECT COUNT(*) FROM 核证条 WHERE 票号=?", (票号,)).fetchone()[0] == 1
    c.close()
