"""ポートフォリオ分析: ランダムポートフォリオによる効率的フロンティアの近似。

scipy 等の最適化ライブラリを使わず、ディリクレ分布で重みを大量に発生させて
最小分散・最大シャープのポートフォリオを探す(空売りなし)。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def returns(closes: pd.DataFrame, freq: str = "D") -> pd.DataFrame:
    """取引日の違う日米銘柄をそろえるため前方補完してからリターン化。freq='W' で週次。"""
    px = closes.ffill().dropna()
    if freq == "W":
        px = px.resample("W-FRI").last()
    return px.pct_change().dropna(how="all").dropna()


def random_portfolios(rets: pd.DataFrame, n: int = 5000, rf: float = 0.0,
                      seed: int = 0) -> pd.DataFrame:
    periods = TRADING_DAYS if len(rets) > 0 and _is_daily(rets) else 52
    mu = rets.mean().to_numpy() * periods
    cov = rets.cov().to_numpy() * periods
    rng = np.random.default_rng(seed)
    k = rets.shape[1]
    w = rng.dirichlet(np.ones(k), n)
    # 1銘柄集中と均等配分も候補に入れる
    w = np.vstack([w, np.eye(k), np.full((1, k), 1 / k)])
    port_ret = w @ mu
    port_vol = np.sqrt(np.einsum("ij,jk,ik->i", w, cov, w))
    sharpe = (port_ret - rf) / port_vol
    df = pd.DataFrame(w, columns=rets.columns)
    df["リターン"] = port_ret
    df["リスク"] = port_vol
    df["シャープ"] = sharpe
    return df


def _is_daily(rets: pd.DataFrame) -> bool:
    if len(rets.index) < 3:
        return True
    return pd.Series(rets.index).diff().median() <= pd.Timedelta(days=3)


def best(pf: pd.DataFrame, tickers: list[str]) -> dict[str, pd.Series]:
    return {
        "最大シャープ": pf.loc[pf["シャープ"].idxmax()],
        "最小分散": pf.loc[pf["リスク"].idxmin()],
        "均等配分": pf.iloc[-1],
    }


def equity(rets: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """日次リバランス(重み一定)の資産推移。"""
    w = weights.reindex(rets.columns).fillna(0.0)
    return (1 + rets @ w).cumprod()


def risk_contribution(rets: pd.DataFrame, weights: pd.Series) -> pd.Series:
    w = weights.reindex(rets.columns).fillna(0.0).to_numpy()
    cov = rets.cov().to_numpy()
    total = w @ cov @ w
    rc = w * (cov @ w) / total if total > 0 else np.zeros_like(w)
    return pd.Series(rc, index=rets.columns)
