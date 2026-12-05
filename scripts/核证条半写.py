#!/usr/bin/env python3
"""核证条半写：模拟半截核证（标记落库后崩溃），拉起后禁止假通过，回滚后方可重核。"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="同核半写-"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db import 库路径, 连接, 预置目录  # noqa: E402
from app.modules import 同票核证, 析钉栈  # noqa: E402


def main() -> int:
    夹具 = json.loads(
        (预置目录 / "同票核证" / "半写袋" / "ticket_attest_torn.json").read_text(encoding="utf-8")
    )
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    析钉栈.初始化(c)
    析钉栈.清场归零(c)
    同票核证.初始化(c)
    名键 = 夹具["名键"]
    票号 = 夹具["半截"]["票号"]
    指纹 = 夹具["票摘要指纹"]
    # 夹具准备：旁听源（权威答/活正格）+ 命中票
    c.execute("INSERT OR REPLACE INTO 权威答(名键,应答摘要,源号) VALUES(?,?,?)", (名键, 指纹, "源甲"))
    c.execute(
        "INSERT INTO 正缓存格(格号,名键,应答摘要,TTL秒,入时,态) VALUES(?,?,?,?,?,?)",
        ("正-同核-撕", 名键, 指纹, 600, 1.0, "活"),
    )
    c.execute(
        "INSERT INTO 命中账(账号,问号,名键,命中态,时,摘要指纹) VALUES(?,?,?,?,?,?)",
        (票号, "问-撕-0001", 名键, "正命中", 1.0, 指纹),
    )
    # 半写：半截标记落库即"崩溃"（核证条未写）
    同票核证.半截标记(c, 票号)
    c.commit()
    c.close()

    # 拉起：点验禁止假通过
    c = 连接()
    验 = 同票核证.点验(c, 票号)
    assert 验["核对位"] != "通过", "半截核证拉起后假通过！"
    assert 验["破"] and 验["破"]["错码"] == "同票核证破"
    # 一交：失败闭 + 半截回滚
    r1 = 同票核证.核对提交(c, 票号)
    assert not r1["ok"] and r1["错码"] == "同票核证破", f"半写未失败闭: {r1}"
    残 = c.execute("SELECT COUNT(*) FROM 核证半截 WHERE 票号=?", (票号,)).fetchone()[0]
    assert 残 == 0, "半截未回滚"
    assert c.execute("SELECT COUNT(*) FROM 核证条 WHERE 票号=?", (票号,)).fetchone()[0] == 0
    # 再交：回滚后干净重核，证号与夹具同源
    r2 = 同票核证.核对提交(c, 票号)
    assert r2["ok"] and r2["核对位"] == "通过", f"回滚后重核未绿: {r2}"
    assert r2["证号"] == 夹具["半截"]["证号"]
    c.close()
    print(f"票号={票号} 半写→点验={验['核对位']} 一交=闭({r1['原因']}) 回滚=净 再交=绿 证号={r2['证号']}")
    print("半写回滚成立")
    return 0


if __name__ == "__main__":
    sys.exit(main())
