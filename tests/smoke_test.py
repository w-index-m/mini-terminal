"""オフライン(デモデータ)での動作確認。  python -m pytest tests/ または python tests/smoke_test.py"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from datetime import date  # noqa: E402

from streamlit.testing.v1 import AppTest  # noqa: E402

from lib import backtest as bt, data, indicators as ind, portfolio as pf  # noqa: E402


def test_functions():
    df = data._demo_ohlcv("MU", date(2022, 1, 1), date(2025, 1, 1))
    c = df["Close"]
    r = ind.rsi(c).dropna()
    assert r.between(0, 100).all()
    assert not ind.macd(c).dropna().empty
    for name, (f, p) in bt.STRATEGIES.items():
        res = bt.run(c, f(c, **p))
        m = bt.metrics(res["strat_ret"], c.pct_change())
        assert "シャープレシオ" in m, name
    g = bt.grid_search(c, "移動平均クロス(トレンド)")
    assert len(g) > 0
    closes = data.load_closes(["MU", "6857.T", "NVDA"], date(2022, 1, 1), date(2025, 1, 1), demo=True)[0]
    rets = pf.returns(closes, "W")
    sims = pf.random_portfolios(rets, 500)
    assert abs(sims[list(rets.columns)].sum(axis=1) - 1).max() < 1e-9


def test_app_runs_demo():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
    at.session_state["demo"] = True
    at.run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 5
    # 戦略をすべて切り替えて例外が出ないこと
    for name in bt.STRATEGIES:
        at.selectbox(key="bt_strat").set_value(name).run()
        assert not at.exception, (name, at.exception)
    # 円換算オン
    at.checkbox(key="jpy").check().run()
    assert not at.exception, at.exception
    # パラメータ探索ボタン
    at.selectbox(key="bt_strat").set_value("移動平均クロス(トレンド)").run()
    at.button[0].click().run()
    assert not at.exception, at.exception
    # 下段の指標をすべて切り替え
    for opt in ["MACD", "ストキャスティクス", "MFI", "RSI"]:
        at.radio[0].set_value(opt).run()
        assert not at.exception, (opt, at.exception)


if __name__ == "__main__":
    test_functions()
    test_app_runs_demo()
    print("OK")
