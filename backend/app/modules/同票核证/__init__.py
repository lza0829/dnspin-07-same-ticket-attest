"""同票核证：对外宣称通过时，命中账与正缓存格摘要必须同票一致。

切口边界：只咬同票核证；邻题各归各桩，本模块不碰，邻题夹具名不入本交付。

角色：析核对主写（核证条/核证半截/命中票指纹）；正缓存格旁听；问询池可只读；权威源旁听。
铁律：
- 同票证须含票号、名键、证号；无证却核对绿即错。
- 同票证物化只许一条：挂析核对侧或命中账行侧，两边各钉一份即错（票号唯一约束兜底）。
- 核对提交与摘要落库同成败；半截核证拉起后禁止假通过，先回滚再重核。
- 邻票禁串本票；连点核对不得冒充双线程（对撞须真线程，见 scripts/同票核对对撞.py）。
- 核证徽与条号同源禁加减；同核号禁止运营手填（证号只由本模块生成，接口不收证号）。
"""
from __future__ import annotations

import hashlib
import sqlite3
import time
from typing import Any

错码 = "同票核证破"
前缀 = "同核"
一致袋键 = "attest.ok"
漂移袋键 = "attest.drift"

# 核证条表与票号外键一次落库；票随账亡（清场级联），不留悬空证。
DDL = """
CREATE TABLE IF NOT EXISTS 核证条 (
  证号 TEXT PRIMARY KEY,
  票号 TEXT NOT NULL UNIQUE,
  名键 TEXT NOT NULL,
  摘要指纹 TEXT NOT NULL,
  挂侧 TEXT NOT NULL,
  时 REAL NOT NULL,
  FOREIGN KEY(票号) REFERENCES 命中账(账号) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS 核证半截 (
  票号 TEXT PRIMARY KEY,
  证号 TEXT NOT NULL,
  阶段 TEXT NOT NULL,
  时 REAL NOT NULL,
  FOREIGN KEY(票号) REFERENCES 命中账(账号) ON DELETE CASCADE
);
"""


def 初始化(c) -> None:
    c.executescript(DDL)
    列 = {r[1] for r in c.execute("PRAGMA table_info(命中账)")}
    if "摘要指纹" not in 列:
        c.execute("ALTER TABLE 命中账 ADD COLUMN 摘要指纹 TEXT")
    c.commit()


def 摘要(s: str) -> str:
    """与底座同算法（sha256 前 16 位），字节摘要不得漂。"""
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _now() -> float:
    return time.time()


def _活正格(c, 名键: str):
    """正缓存格旁听：只读活格，不写。"""
    return c.execute(
        "SELECT 应答摘要 FROM 正缓存格 WHERE 名键=? AND 态='活' ORDER BY 入时 DESC LIMIT 1",
        (名键,),
    ).fetchone()


def _落票(c, 票号: str, 名键: str, 指纹: str) -> bool:
    try:
        c.execute(
            "INSERT INTO 命中账(账号,问号,名键,命中态,时,摘要指纹) VALUES(?,?,?,?,?,?)",
            (票号, f"问-{票号}", 名键, "正命中", _now(), 指纹),
        )
        return True
    except sqlite3.IntegrityError:
        return False


def 开票(c, 名键: str, 摘要指纹: str | None = None, 票号: str | None = None, 提交: bool = True) -> dict:
    """开一张命中票并落摘要指纹（析核对主写命中账）。

    指纹缺省取当前活正格摘要（旁听）；接口层只传名键，指纹/票号不许运营手填。
    """
    指纹 = 摘要指纹
    if 指纹 is None:
        正 = _活正格(c, 名键)
        if not 正:
            return {"ok": False, "错码": 错码, "原因": "正格缺失", "名键": 名键}
        指纹 = 正["应答摘要"]
    号 = 票号 or f"账-同-{名键}-{int(_now() * 1000)}"
    if not _落票(c, 号, 名键, 指纹):
        c.rollback()
        return {"ok": False, "错码": 错码, "原因": "票号撞号", "名键": 名键}
    if 提交:
        c.commit()
    return {"ok": True, "票号": 号, "名键": 名键, "摘要指纹": 指纹}


def 灌种(c) -> dict:
    """灌两袋样张：漂移摘要袋与一致袋分键。可重入（已种不重复开票）。"""
    初始化(c)
    袋 = (
        ("一致袋", "账-同-一致-0001", 一致袋键, "10.7.0.1", "10.7.0.1"),
        ("漂移摘要袋", "账-同-漂移-0001", 漂移袋键, "10.7.0.2", "10.7.0.9"),
    )
    出: dict[str, Any] = {"ok": True}
    for 袋名, 票号, 名键, 权威应答, 票应答 in 袋:
        正摘要 = 摘要(权威应答)
        # 夹具准备：权威源旁听数据 + 活正格（非核对路径，不违旁听戒）
        c.execute(
            "INSERT OR REPLACE INTO 权威答(名键,应答摘要,源号) VALUES(?,?,?)",
            (名键, 正摘要, "源甲"),
        )
        if not c.execute(
            "SELECT 格号 FROM 正缓存格 WHERE 名键=? AND 态='活'", (名键,)
        ).fetchone():
            c.execute(
                "INSERT INTO 正缓存格(格号,名键,应答摘要,TTL秒,入时,态) VALUES(?,?,?,?,?,?)",
                (f"正-同核-{名键}", 名键, 正摘要, 600, _now(), "活"),
            )
        if not c.execute("SELECT 账号 FROM 命中账 WHERE 账号=?", (票号,)).fetchone():
            _落票(c, 票号, 名键, 摘要(票应答))
        出[f"{袋名}票号"] = 票号
    c.commit()
    return 出


def 半截标记(c, 票号: str) -> dict:
    """半写演练入口：只落半截标记（核证条未写），模拟崩溃现场。证号由本模块生成。"""
    证号 = f"{前缀}-{票号}"
    c.execute(
        "INSERT OR REPLACE INTO 核证半截(票号,证号,阶段,时) VALUES(?,?,?,?)",
        (票号, 证号, "半", _now()),
    )
    return {"ok": True, "票号": 票号, "证号": 证号, "阶段": "半"}


def 核对提交(c, 票号: str) -> dict:
    """核对提交：命中票指纹与活正格摘要同票对拍。一致→落证（同事务）；否则失败闭。"""

    def 破(原因: str, **kw) -> dict:
        return {"ok": False, "错码": 错码, "原因": 原因, "票号": 票号, **kw}

    # 半截核证拉起：先回滚，禁止假通过
    if c.execute("SELECT 1 FROM 核证半截 WHERE 票号=?", (票号,)).fetchone():
        c.execute("DELETE FROM 核证半截 WHERE 票号=?", (票号,))
        c.commit()
        return 破("半截核证已回滚")
    账 = c.execute("SELECT 名键,摘要指纹 FROM 命中账 WHERE 账号=?", (票号,)).fetchone()
    if not 账:
        return 破("票号不存在")
    名键, 指纹 = 账["名键"], 账["摘要指纹"]
    if not 指纹:
        return 破("票无摘要指纹", 名键=名键)
    正 = _活正格(c, 名键)
    if not 正:
        return 破("正格缺失", 名键=名键)
    格摘要 = 正["应答摘要"]
    # 已有证：复验同源，不增不减证号
    证 = c.execute(
        "SELECT 证号,摘要指纹 FROM 核证条 WHERE 票号=?", (票号,)
    ).fetchone()
    if 证:
        if 证["摘要指纹"] == 指纹 == 格摘要:
            return {
                "ok": True, "核对位": "通过", "票号": 票号, "名键": 名键,
                "摘要指纹": 证["摘要指纹"], "证号": 证["证号"], "挂侧": "析核对", "复验": True,
            }
        return 破("摘要漂移", 名键=名键)
    # 无证：漂移即失败闭，不落条
    if 指纹 != 格摘要:
        return 破("摘要漂移", 名键=名键, 票摘要=指纹, 正格摘要=格摘要)
    # 一致：半截标记→落证→清标记，核对提交与摘要落库同成败
    证号 = f"{前缀}-{票号}"
    try:
        c.execute(
            "INSERT INTO 核证半截(票号,证号,阶段,时) VALUES(?,?,?,?)",
            (票号, 证号, "半", _now()),
        )
        c.execute(
            "INSERT INTO 核证条(证号,票号,名键,摘要指纹,挂侧,时) VALUES(?,?,?,?,?,?)",
            (证号, 票号, 名键, 指纹, "析核对", _now()),
        )
        c.execute("DELETE FROM 核证半截 WHERE 票号=?", (票号,))
        c.commit()
    except sqlite3.IntegrityError:
        c.rollback()  # 同票撞单/双钉 → 失败闭，不留半截
        return 破("同票撞单失败闭", 名键=名键)
    return {
        "ok": True, "核对位": "通过", "票号": 票号, "名键": 名键,
        "摘要指纹": 指纹, "证号": 证号, "挂侧": "析核对",
    }


def 点验(c, 票号: str) -> dict:
    """按票号过滤点验：四字段（票号/名键/摘要指纹/证号）+ 旁听。无证却绿即错。"""
    账 = c.execute("SELECT 名键,摘要指纹 FROM 命中账 WHERE 账号=?", (票号,)).fetchone()
    if not 账:
        return {"ok": False, "错码": 错码, "原因": "票号不存在", "票号": 票号, "核对位": "未齐"}
    名键, 指纹 = 账["名键"], 账["摘要指纹"]
    正 = _活正格(c, 名键)
    权 = c.execute("SELECT 应答摘要 FROM 权威答 WHERE 名键=?", (名键,)).fetchone()  # 权威源旁听
    证 = c.execute(
        "SELECT 证号,摘要指纹,挂侧 FROM 核证条 WHERE 票号=?", (票号,)
    ).fetchone()
    半 = c.execute("SELECT 1 FROM 核证半截 WHERE 票号=?", (票号,)).fetchone()
    破情 = {"错码": 错码, "原因": "半截核证未回滚"} if 半 else None
    # 通过的唯一条件：有证 + 无半截 + 票指纹==证指纹==活正格摘要（权威旁听不参与判定）
    绿 = (
        bool(证) and not 半 and bool(指纹) and 正 is not None
        and 证["摘要指纹"] == 指纹 == 正["应答摘要"]
    )
    return {
        "ok": True,
        "票号": 票号,
        "名键": 名键,
        "摘要指纹": 指纹,
        "证号": 证["证号"] if 证 else None,
        "挂侧": 证["挂侧"] if 证 else None,
        "核对位": "通过" if 绿 else "未齐",
        "旁听": {
            "正格摘要": 正["应答摘要"] if 正 else None,
            "权威摘要": 权["应答摘要"] if 权 else None,
        },
        "破": 破情,
    }


def 列表(c) -> list[dict[str, Any]]:
    return [dict(r) for r in c.execute("SELECT * FROM 核证条 ORDER BY 时").fetchall()]
