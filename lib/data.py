"""価格データ・企業情報の取得(yfinance)と、オフライン用のデモデータ生成。

すべての取得関数は st.cache_data でキャッシュし、無料の Yahoo Finance 以外の
API キーは使わない。
"""
from __future__ import annotations

import zlib
from datetime import date

import numpy as np
import pandas as pd
import streamlit as st

# 既定のウォッチリスト(AI インフラ・半導体・光通信まわり)
WATCHLIST: dict[str, str] = {
    "5803.T": "フジクラ",
    "6857.T": "アドバンテスト",
    "8035.T": "東京エレクトロン",
    "6146.T": "ディスコ",
    "5802.T": "住友電気工業",
    "VRT": "Vertiv",
    "MU": "Micron",
    "NVDA": "NVIDIA",
    "AVGO": "Broadcom",
    "TSM": "TSMC (ADR)",
    "COHR": "Coherent",
    "ANET": "Arista Networks",
}
DEFAULT_SELECTION = ["5803.T", "6857.T", "VRT", "MU", "NVDA"]

BENCHMARKS: dict[str, str] = {
    "^N225": "日経平均",
    "1306.T": "TOPIX連動ETF",
    "^GSPC": "S&P 500",
    "^SOX": "フィラデルフィア半導体指数",
    "SPY": "SPY (S&P 500 ETF)",
}

FX_TICKER = "JPY=X"  # 1 USD あたりの円

INFO_FIELDS: dict[str, str] = {
    "shortName": "銘柄名",
    "sector": "セクター",
    "industry": "業種",
    "currency": "通貨",
    "marketCap": "時価総額",
    "trailingPE": "PER(実績)",
    "forwardPE": "PER(予想)",
    "priceToBook": "PBR",
    "dividendYield": "配当利回り",
    "returnOnEquity": "ROE",
    "profitMargins": "純利益率",
    "revenueGrowth": "売上成長率(前年比)",
    "earningsGrowth": "利益成長率(前年比)",
    "beta": "ベータ",
    "fiftyTwoWeekHigh": "52週高値",
    "fiftyTwoWeekLow": "52週安値",
    "targetMeanPrice": "アナリスト目標株価(平均)",
    "recommendationKey": "アナリスト推奨",
}


def label(ticker: str) -> str:
    name = WATCHLIST.get(ticker) or BENCHMARKS.get(ticker)
    return f"{ticker} {name}" if name else ticker


def currency_of(ticker: str) -> str:
    """通貨の簡易判定: 東証(.T)と日本の指数は円、それ以外は米ドルとみなす。"""
    if ticker.endswith(".T") or ticker in ("^N225", "^TPX"):
        return "JPY"
    return "USD"


# ---------------------------------------------------------------- デモデータ

def _seed(ticker: str) -> int:
    return zlib.crc32(ticker.encode())


def _demo_ohlcv(ticker: str, start: date, end: date) -> pd.DataFrame:
    """共通の「市場ファクター」を持つ幾何ブラウン運動。相関や β も意味のある値になる。"""
    idx = pd.bdate_range(start, end)
    n = len(idx)
    market = np.random.default_rng(12345).normal(0.0004, 0.011, n)
    rng = np.random.default_rng(_seed(ticker))
    beta = rng.uniform(0.6, 1.8)
    idio = rng.normal(rng.uniform(-0.0002, 0.0008), rng.uniform(0.008, 0.022), n)
    if ticker == FX_TICKER:
        rets = np.random.default_rng(7).normal(0.0001, 0.005, n)
        base = 150.0
    else:
        rets = beta * market + idio
        base = rng.uniform(20, 300) * (10 if currency_of(ticker) == "JPY" else 1)
    close = base * np.exp(np.cumsum(rets))
    open_ = close * np.exp(rng.normal(0, 0.004, n))
    spread = np.abs(rng.normal(0, 0.008, n))
    high = np.maximum(open_, close) * (1 + spread)
    low = np.minimum(open_, close) * (1 - spread)
    vol = rng.lognormal(14, 0.4, n) * (1 + 5 * np.abs(rets))
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol.round()},
        index=idx,
    )


# ---------------------------------------------------------------- 取得

class _NoData(Exception):
    pass


@st.cache_data(ttl=60 * 60, show_spinner=False)
def _fetch_ohlcv(ticker: str, start: date, end: date, demo: bool) -> pd.DataFrame:
    if demo:
        return _demo_ohlcv(ticker, start, end)
    import yfinance as yf

    try:
        df = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
    except Exception as e:  # ネットワーク・銘柄コード誤り等
        raise _NoData(ticker) from e
    if df is None or df.empty:
        raise _NoData(ticker)  # 例外にして、失敗をキャッシュしない
    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df.index = df.index.normalize()
    return df[~df.index.duplicated(keep="last")].dropna(subset=["Close"])


def load_ohlcv(ticker: str, start: date, end: date, demo: bool = False) -> pd.DataFrame:
    """1銘柄の日足(調整後)。取れなければ空の DataFrame を返す(失敗はキャッシュしない)。"""
    try:
        return _fetch_ohlcv(ticker, start, end, demo)
    except _NoData:
        return pd.DataFrame()


def load_closes(tickers: list[str], start: date, end: date, demo: bool = False
                ) -> tuple[pd.DataFrame, list[str]]:
    """複数銘柄の終値を横に並べる。戻り値は (終値表, 取得できなかった銘柄)。"""
    cols, failed = {}, []
    for t in tickers:
        df = load_ohlcv(t, start, end, demo)
        if df.empty:
            failed.append(t)
        else:
            cols[t] = df["Close"]
    closes = pd.DataFrame(cols).sort_index()
    return closes, failed


def to_jpy(closes: pd.DataFrame, start: date, end: date, demo: bool = False) -> pd.DataFrame:
    """米ドル建て銘柄をドル円で円換算する(為替が取れなければそのまま返す)。"""
    usd_cols = [c for c in closes.columns if currency_of(c) == "USD"]
    if not usd_cols:
        return closes
    fx = load_ohlcv(FX_TICKER, start, end, demo)
    if fx.empty:
        return closes
    fx_close = fx["Close"].reindex(closes.index).ffill().bfill()
    out = closes.copy()
    out[usd_cols] = out[usd_cols].mul(fx_close, axis=0)
    return out


@st.cache_data(ttl=6 * 60 * 60, show_spinner=False)
def load_info(ticker: str, demo: bool = False) -> dict:
    """企業情報(PER・PBR など)。取れない項目は None。"""
    if demo:
        rng = np.random.default_rng(_seed(ticker))
        return {
            "shortName": WATCHLIST.get(ticker, ticker) + "(デモ)",
            "sector": "Technology", "industry": "Semiconductors",
            "currency": currency_of(ticker),
            "marketCap": float(rng.uniform(1e10, 2e12)),
            "trailingPE": float(rng.uniform(10, 60)), "forwardPE": float(rng.uniform(8, 45)),
            "priceToBook": float(rng.uniform(1, 15)), "dividendYield": float(rng.uniform(0, 3)),
            "returnOnEquity": float(rng.uniform(0.02, 0.4)),
            "profitMargins": float(rng.uniform(0.02, 0.5)),
            "revenueGrowth": float(rng.uniform(-0.1, 0.8)),
            "earningsGrowth": float(rng.uniform(-0.3, 1.5)),
            "beta": float(rng.uniform(0.6, 2.0)),
            "fiftyTwoWeekHigh": None, "fiftyTwoWeekLow": None,
            "targetMeanPrice": None, "recommendationKey": "buy",
        }
    import yfinance as yf

    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        info = {}
    return {k: info.get(k) for k in INFO_FIELDS}
