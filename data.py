"""データ取得。OpenBB V5 はプロバイダ別の名前空間 (obb.yfinance / obb.fred)。"""
import os
from datetime import date, timedelta

import pandas as pd
from dotenv import load_dotenv

load_dotenv()


def history(symbol: str, years: int = 10) -> pd.DataFrame:
    from openbb import obb  # 初回の読み込みが重いので遅延import

    start = date.today() - timedelta(days=365 * years + 5)
    df = obb.yfinance.equity.price.historical(
        symbol=symbol, start_date=start.isoformat()
    ).to_df()
    df.index = pd.to_datetime(df.index)
    df = df[["open", "high", "low", "close"]].dropna()
    if df.empty:
        raise ValueError(f"{symbol}: データがありません")
    return df


def us10y() -> str | None:
    """FRED_API_KEY があるときだけ米10年債利回りを返す。"""
    key = os.getenv("FRED_API_KEY")
    if not key:
        return None
    from openbb import obb

    obb.user.credentials.fred_api_key = key
    start = date.today() - timedelta(days=30)
    df = obb.fred.economy.fred_series(symbol="DGS10", start_date=start.isoformat()).to_df()
    s = df.select_dtypes("number").iloc[:, 0].dropna()
    return f"{s.iloc[-1]:.2f}% ({pd.to_datetime(s.index[-1]):%m/%d})"
