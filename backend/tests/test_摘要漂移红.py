"""摘要漂移红：票指纹与活正格摘要不一致 → 失败闭，不落条，点验不得绿。"""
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


def test_漂移摘要核对失败闭():
    c = 连接()
    种 = 同票核证.灌种(c)
    票号 = 种["漂移摘要袋票号"]
    r = 同票核证.核对提交(c, 票号)
    assert not r["ok"]
    assert r["错码"] == "同票核证破"
    assert r["原因"] == "摘要漂移"
    # 失败闭：不落条、不留半截
    assert c.execute("SELECT COUNT(*) FROM 核证条 WHERE 票号=?", (票号,)).fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM 核证半截 WHERE 票号=?", (票号,)).fetchone()[0] == 0
    c.close()


def test_漂移样张按票号过滤对拍():
    c = 连接()
    种 = 同票核证.灌种(c)
    票号 = 种["漂移摘要袋票号"]
    同票核证.核对提交(c, 票号)
    # 摘要漂移样张按票号过滤后对拍
    账 = c.execute("SELECT 名键,摘要指纹 FROM 命中账 WHERE 账号=?", (票号,)).fetchone()
    正 = c.execute(
        "SELECT 应答摘要 FROM 正缓存格 WHERE 名键=? AND 态='活'", (账["名键"],)
    ).fetchone()
    assert 账["摘要指纹"] != 正["应答摘要"]
    # 点验不得绿、无证号
    v = 同票核证.点验(c, 票号)
    assert v["核对位"] != "通过"
    assert v["证号"] is None
    c.close()


def test_权威旁听不得冒充已核():
    # 权威源旁听与票指纹一致，但无核证条 → 无证却绿即错
    c = 连接()
    种 = 同票核证.灌种(c)
    票号 = 种["一致袋票号"]  # 不提交核对，直接点验
    v = 同票核证.点验(c, 票号)
    assert v["旁听"]["权威摘要"] == v["摘要指纹"]
    assert v["核对位"] != "通过"
    assert v["证号"] is None
    c.close()
