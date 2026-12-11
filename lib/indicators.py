"""テクニカル指標(pandas のみで実装、外部の TA ライブラリ不要)。"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder の RSI(指数平滑)。"""
    diff = close.diff()
    gain = diff.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-diff.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0).where(gain.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    return pd.DataFrame({"mid": mid, "upper": mid + k * sd, "lower": mid - k * sd})


def stochastic(df: pd.DataFrame, n: int = 14, d: int = 3) -> pd.DataFrame:
    low_n = df["Low"].rolling(n, min_periods=n).min()
    high_n = df["High"].rolling(n, min_periods=n).max()
    k = 100 * (df["Close"] - low_n) / (high_n - low_n).replace(0, np.nan)
    return pd.DataFrame({"%K": k, "%D": k.rolling(d).mean()})


def mfi(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """Money Flow Index(出来高加重の RSI)。"""
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    flow = tp * df["Volume"]
    up = flow.where(tp.diff() > 0, 0.0).rolling(n).sum()
    down = flow.where(tp.diff() < 0, 0.0).rolling(n).sum()
    return 100 - 100 / (1 + up / down.replace(0, np.nan))


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["Close"].shift()
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(),
                    (df["Low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def crosses(fast: pd.Series, slow: pd.Series) -> pd.DataFrame:
    """ゴールデンクロス(+1)/デッドクロス(-1)の発生日。"""
    above = (fast > slow).astype(int)
    valid = fast.notna() & slow.notna()
    chg = above.diff().where(valid & valid.shift(fill_value=False))
    events = chg[chg.isin([1, -1])]
    return pd.DataFrame({"type": events.map({1: "ゴールデンクロス", -1: "デッドクロス"})})
