#!/usr/bin/env python3
"""同票核对对撞：双线程同票提交，必须失败闭。

- 真双线程（threading.Barrier 同刻起跑）；连点核对不得冒充双线程。
- 不变量：同票核证条 ≤ 1；无半截残留；失败方错码=同票核证破；双方若同绿则证号同源。
"""
import os
import sys
import tempfile
import threading
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="同核对撞-"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db import 库路径, 连接  # noqa: E402
from app.modules import 同票核证, 析钉栈  # noqa: E402


def 备场() -> str:
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    析钉栈.初始化(c)
    析钉栈.清场归零(c)
    同票核证.初始化(c)
    种 = 同票核证.灌种(c)
    c.close()
    return 种["一致袋票号"]


def main() -> int:
    票号 = 备场()
    栅栏 = threading.Barrier(2)
    出 = [None, None]
    线号 = [None, None]

    def 干(i: int) -> None:
        c = 连接()
        try:
            线号[i] = threading.get_ident()
            栅栏.wait()
            出[i] = 同票核证.核对提交(c, 票号)
        finally:
            c.close()

    线程 = [threading.Thread(target=干, args=(i,)) for i in range(2)]
    for t in 线程:
        t.start()
    for t in 线程:
        t.join()

    assert 线号[0] != 线号[1], "须为真双线程，连点不得冒充"
    c = 连接()
    条 = c.execute("SELECT * FROM 核证条 WHERE 票号=?", (票号,)).fetchall()
    残 = c.execute("SELECT COUNT(*) FROM 核证半截 WHERE 票号=?", (票号,)).fetchone()[0]
    c.close()
    for r in 出:
        assert r is not None, "线程无回执"
        assert r["ok"] or r.get("错码") == "同票核证破", f"未知失败口径: {r}"
    assert len(条) <= 1, f"同票物化越一: {len(条)}"
    assert 残 == 0, "半截残留未回滚"
    绿 = [r for r in 出 if r["ok"]]
    if len(绿) == 2:
        assert 绿[0]["证号"] == 绿[1]["证号"], "同票两证号，徽条不同源"
    print(f"票号={票号}")
    for i, r in enumerate(出):
        口径 = f"绿(证号={r['证号']})" if r["ok"] else f"闭({r.get('错码')}:{r.get('原因')})"
        print(f"线程{i}: {口径}")
    print(f"核证条={len(条)} 半截残={残} → 失败闭成立")
    return 0


if __name__ == "__main__":
    sys.exit(main())
