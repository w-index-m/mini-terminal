"""シンプルなロングオンリーのバックテスト。

シグナルは当日終値で判定し、翌営業日からポジションを持つ(先読み防止のため 1 日ずらす)。
売買のたびに片道コスト(bps)を差し引く。
"""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

from . import indicators as ind

TRADING_DAYS = 252


# ---------------------------------------------------------------- 戦略

def _stateful(entry: pd.Series, exit_: pd.Series) -> pd.Series:
    """entry で建て、exit で手仕舞う 0/1 ポジション。"""
    pos, state = [], 0
    for e, x in zip(entry.to_numpy(), exit_.to_numpy()):
        if state == 0 and e:
            state = 1
        elif state == 1 and x:
            state = 0
        pos.append(state)
    return pd.Series(pos, index=entry.index, dtype=float)


def buy_hold(close: pd.Series) -> pd.Series:
    return pd.Series(1.0, index=close.index)


def ma_cross(close: pd.Series, fast: int = 20, slow: int = 100) -> pd.Series:
    f, s = ind.sma(close, fast), ind.sma(close, slow)
    return (f > s).astype(float)


def rsi_reversion(close: pd.Series, n: int = 14, low: float = 30, high: float = 70) -> pd.Series:
    r = ind.rsi(close, n)
    return _stateful(r < low, r > high)


def bollinger_reversion(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.Series:
    bb = ind.bollinger(close, n, k)
    return _stateful(close < bb["lower"], close > bb["mid"])


def macd_trend(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.Series:
    m = ind.macd(close, fast, slow, signal)
    return (m["macd"] > m["signal"]).astype(float)


STRATEGIES = {
    "移動平均クロス(トレンド)": (ma_cross, {"fast": 20, "slow": 100}),
    "MACD(トレンド)": (macd_trend, {"fast": 12, "slow": 26, "signal": 9}),
    "RSI 逆張り": (rsi_reversion, {"n": 14, "low": 30, "high": 70}),
    "ボリンジャー逆張り": (bollinger_reversion, {"n": 20, "k": 2.0}),
    "バイ&ホールド": (buy_hold, {}),
}

GRIDS = {
    "移動平均クロス(トレンド)": {"fast": [5, 10, 20, 30, 50], "slow": [50, 75, 100, 150, 200]},
    "MACD(トレンド)": {"fast": [8, 12, 16], "slow": [21, 26, 34], "signal": [5, 9, 12]},
    "RSI 逆張り": {"n": [7, 14, 21], "low": [20, 25, 30, 35], "high": [60, 65, 70, 75]},
    "ボリンジャー逆張り": {"n": [10, 20, 30, 40], "k": [1.5, 2.0, 2.5]},
}


def _valid(params: dict) -> bool:
    return params.get("fast", 0) < params.get("slow", np.inf) and \
        params.get("low", 0) < params.get("high", np.inf)


# ---------------------------------------------------------------- 実行・評価

def run(close: pd.Series, position: pd.Series, cost_bps: float = 10.0) -> pd.DataFrame:
    close = close.dropna()
    position = position.reindex(close.index).fillna(0.0)
    held = position.shift(1).fillna(0.0)            # 翌日から保有
    asset_ret = close.pct_change().fillna(0.0)
    turnover = held.diff().abs().fillna(held.iloc[0] if len(held) else 0.0)
    strat_ret = held * asset_ret - turnover * cost_bps / 10_000
    return pd.DataFrame({
        "close": close,
        "position": held,
        "asset_ret": asset_ret,
        "strat_ret": strat_ret,
        "equity": (1 + strat_ret).cumprod(),
        "bh_equity": (1 + asset_ret).cumprod(),
        "trade": turnover,
    })


def drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1


def metrics(ret: pd.Series, bench: pd.Series | None = None, rf: float = 0.0) -> dict:
    """年率リターン・シャープ・ソルティノ・最大DD・カルマー、ベンチマーク比 α/β。"""
    ret = ret.dropna()
    if len(ret) < 2:
        return {}
    eq = (1 + ret).cumprod()
    years = len(ret) / TRADING_DAYS
    cagr = eq.iloc[-1] ** (1 / years) - 1 if years > 0 and eq.iloc[-1] > 0 else np.nan
    vol = ret.std() * np.sqrt(TRADING_DAYS)
    excess = ret - rf / TRADING_DAYS
    sharpe = excess.mean() / ret.std() * np.sqrt(TRADING_DAYS) if ret.std() > 0 else np.nan
    downside = ret[ret < 0].std() * np.sqrt(TRADING_DAYS)
    sortino = excess.mean() * TRADING_DAYS / downside if downside > 0 else np.nan
    mdd = drawdown(eq).min()
    out = {
        "累積リターン": eq.iloc[-1] - 1,
        "年率リターン(CAGR)": cagr,
        "年率ボラティリティ": vol,
        "シャープレシオ": sharpe,
        "ソルティノレシオ": sortino,
        "最大ドローダウン": mdd,
        "カルマーレシオ": cagr / abs(mdd) if mdd < 0 else np.nan,
        "日次勝率": (ret[ret != 0] > 0).mean() if (ret != 0).any() else np.nan,
    }
    if bench is not None:
        b = bench.reindex(ret.index).fillna(0.0)
        if b.var() > 0:
            beta = np.cov(ret, b)[0, 1] / b.var()
            alpha = (ret.mean() - beta * b.mean()) * TRADING_DAYS
            te = (ret - b).std() * np.sqrt(TRADING_DAYS)
            out.update({
                "ベータ": beta,
                "年率アルファ": alpha,
                "インフォメーションレシオ": (ret - b).mean() * TRADING_DAYS / te if te > 0 else np.nan,
            })
    return out


def trades(bt: pd.DataFrame) -> pd.DataFrame:
    """建玉ごとの売買記録。"""
    pos = bt["position"]
    chg = pos.diff().fillna(pos.iloc[0])
    entries = list(bt.index[chg > 0])
    exits = list(bt.index[chg < 0])
    rows = []
    for i, ent in enumerate(entries):
        ext = next((x for x in exits if x > ent), None)
        last = ext if ext is not None else bt.index[-1]
        seg = bt.loc[ent:last, "strat_ret"].iloc[: len(bt.loc[ent:last]) - (1 if ext is not None else 0)]
        rows.append({
            "エントリー": str(ent.date()),
            "エグジット": str(ext.date()) if ext is not None else "保有中",
            "保有日数": len(seg),
            "損益率": (1 + seg).prod() - 1,
        })
    return pd.DataFrame(rows)


def grid_search(close: pd.Series, name: str, cost_bps: float = 10.0,
                train_ratio: float = 0.7) -> pd.DataFrame:
    """前半(学習期間)でパラメータを総当たりし、後半(検証期間)の成績も並べる。"""
    func, _ = STRATEGIES[name]
    grid = GRIDS[name]
    close = close.dropna()
    split = close.index[int(len(close) * train_ratio)]
    rows = []
    for values in product(*grid.values()):
        params = dict(zip(grid.keys(), values))
        if not _valid(params):
            continue
        bt = run(close, func(close, **params), cost_bps)   # 指標は全期間で計算、評価を分割
        tr = metrics(bt.loc[:split, "strat_ret"])
        te = metrics(bt.loc[split:, "strat_ret"].iloc[1:])
        rows.append({**params,
                     "学習 シャープ": tr.get("シャープレシオ"),
                     "学習 CAGR": tr.get("年率リターン(CAGR)"),
                     "検証 シャープ": te.get("シャープレシオ"),
                     "検証 CAGR": te.get("年率リターン(CAGR)"),
                     "検証 最大DD": te.get("最大ドローダウン")})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values("学習 シャープ", ascending=False).reset_index(drop=True)
