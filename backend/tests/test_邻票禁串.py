"""邻票禁串：本票的证、指纹、旁听只按本票号过滤，邻票不得串入。"""
from app.db import 连接, 库路径
from app.modules import 析钉栈, 同票核证


def setup_function():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    析钉栈.初始化(c)
    析钉栈.清场归零(c)
    同票核证.初始化(c)
    c.close()


def test_邻票禁串本票():
    c = 连接()
    种 = 同票核证.灌种(c)
    甲, 乙 = 种["一致袋票号"], 种["漂移摘要袋票号"]
    # seed 漂移摘要袋与一致袋分键
    名甲 = c.execute("SELECT 名键 FROM 命中账 WHERE 账号=?", (甲,)).fetchone()["名键"]
    名乙 = c.execute("SELECT 名键 FROM 命中账 WHERE 账号=?", (乙,)).fetchone()["名键"]
    assert 名甲 != 名乙
    # 甲绿
    r甲 = 同票核证.核对提交(c, 甲)
    assert r甲["ok"] and r甲["核对位"] == "通过"
    # 乙仍红：不借甲的证、不借甲的格
    r乙 = 同票核证.核对提交(c, 乙)
    assert not r乙["ok"] and r乙["错码"] == "同票核证破"
    v乙 = 同票核证.点验(c, 乙)
    assert v乙["核对位"] != "通过" and v乙["证号"] is None
    # 全库只甲一条证
    条 = c.execute("SELECT * FROM 核证条").fetchall()
    assert len(条) == 1 and 条[0]["票号"] == 甲
    # 乙的旁听只取乙名键的活正格（按票号过滤，不串甲格）
    正乙 = c.execute(
        "SELECT 应答摘要 FROM 正缓存格 WHERE 名键=? AND 态='活'", (名乙,)
    ).fetchone()
    assert v乙["旁听"]["正格摘要"] == 正乙["应答摘要"]
    assert v乙["旁听"]["正格摘要"] != r甲["摘要指纹"]
    # 甲的点验不受乙的红影响
    v甲 = 同票核证.点验(c, 甲)
    assert v甲["核对位"] == "通过" and v甲["证号"] == r甲["证号"]
    c.close()
