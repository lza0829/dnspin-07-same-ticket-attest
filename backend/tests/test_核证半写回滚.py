"""核证半写回滚：半截核证拉起后禁止假通过，先回滚再允许干净重核。"""
import json

from app.db import 连接, 库路径, 预置目录
from app.modules import 析钉栈, 同票核证

夹具路径 = 预置目录 / "同票核证" / "半写袋" / "ticket_attest_torn.json"


def setup_function():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    析钉栈.初始化(c)
    析钉栈.清场归零(c)
    同票核证.初始化(c)
    c.close()


def _备撕票(c, 夹具):
    """夹具准备：旁听源（权威答/活正格）与命中票，指纹同夹具。"""
    指纹 = 夹具["票摘要指纹"]
    c.execute(
        "INSERT OR REPLACE INTO 权威答(名键,应答摘要,源号) VALUES(?,?,?)",
        (夹具["名键"], 指纹, "源甲"),
    )
    c.execute(
        "INSERT OR REPLACE INTO 正缓存格(格号,名键,应答摘要,TTL秒,入时,态) VALUES(?,?,?,?,?,?)",
        ("正-同核-撕", 夹具["名键"], 指纹, 600, 1.0, "活"),
    )
    c.execute(
        "INSERT OR REPLACE INTO 命中账(账号,问号,名键,命中态,时,摘要指纹) VALUES(?,?,?,?,?,?)",
        (夹具["半截"]["票号"], "问-撕-0001", 夹具["名键"], "正命中", 1.0, 指纹),
    )
    c.commit()


def test_半截核证禁止假通过且回滚后可重核():
    夹具 = json.loads(夹具路径.read_text(encoding="utf-8"))
    票号 = 夹具["半截"]["票号"]
    c = 连接()
    _备撕票(c, 夹具)
    # 模拟崩溃现场：半截标记落库，核证条未写
    同票核证.半截标记(c, 票号)
    c.commit()
    # 拉起后点验：禁止假通过
    v = 同票核证.点验(c, 票号)
    assert v["核对位"] == 夹具["期望"]["核对位"]
    assert v["破"] and v["破"]["错码"] == 夹具["期望"]["错码"]
    # 核对提交：失败闭，半截回滚，不落条
    r1 = 同票核证.核对提交(c, 票号)
    assert not r1["ok"] and r1["错码"] == "同票核证破"
    assert c.execute("SELECT COUNT(*) FROM 核证半截 WHERE 票号=?", (票号,)).fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM 核证条 WHERE 票号=?", (票号,)).fetchone()[0] == 0
    # 回滚后重核：干净通过，证号与夹具同源
    r2 = 同票核证.核对提交(c, 票号)
    assert r2["ok"] and r2["核对位"] == "通过"
    assert r2["证号"] == 夹具["半截"]["证号"]
    assert c.execute("SELECT COUNT(*) FROM 核证条 WHERE 票号=?", (票号,)).fetchone()[0] == 1
    c.close()


def test_核对提交与摘要落库同成败():
    # 半截状态下提交：证与指纹一个都不许落（同败）；回滚后重核：一起落（同成）
    夹具 = json.loads(夹具路径.read_text(encoding="utf-8"))
    票号 = 夹具["半截"]["票号"]
    c = 连接()
    _备撕票(c, 夹具)
    同票核证.半截标记(c, 票号)
    c.commit()
    同票核证.核对提交(c, 票号)
    assert c.execute("SELECT COUNT(*) FROM 核证条").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM 核证半截").fetchone()[0] == 0
    r = 同票核证.核对提交(c, 票号)
    assert r["ok"]
    条 = c.execute("SELECT * FROM 核证条 WHERE 票号=?", (票号,)).fetchone()
    assert 条["摘要指纹"] == 夹具["票摘要指纹"]
    c.close()
