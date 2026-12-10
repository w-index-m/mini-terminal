"""移動平均クロス vs バイ・アンド・ホールド。ルールは固定で最適化しない。"""
import pandas as pd
import vectorbt as vbt

COST = dict(fees=0.001, slippage=0.001, init_cash=10_000, freq="1D")


def signals(close: pd.Series, fast: int = 50, slow: int = 200) -> pd.Series:
    """終値で判定し、1本ずらして次の足で持つかどうか。"""
    want = close.rolling(fast).mean() > close.rolling(slow).mean()
    return want.shift(1, fill_value=False).astype(bool)


def _stats(df: pd.DataFrame, hold: pd.Series) -> dict:
    pf = vbt.Portfolio.from_signals(
        df["close"], entries=hold, exits=~hold, price=df["open"], **COST
    )
    return {
        "return": float(pf.total_return()) * 100,
        "maxdd": float(pf.max_drawdown()) * 100,
        "trades": int(pf.orders.count()),
    }


def run(df: pd.DataFrame, oos: float = 0.3) -> dict:
    """指標が出そろう200本目より後を比較し、最後の30%をサンプル外にする。"""
    if len(df) < 400:
        raise ValueError("バックテストには400営業日以上必要です")
    hold = signals(df["close"])
    df, hold = df.iloc[200:], hold.iloc[200:]
    cut = int(len(df) * (1 - oos))
    out = {}
    for name, part in (("前半70%", slice(None, cut)), ("後半30% (サンプル外)", slice(cut, None))):
        d, h = df.iloc[part], hold.iloc[part]
        out[name] = {
            "期間": f"{d.index[0]:%Y-%m} 〜 {d.index[-1]:%Y-%m}",
            "50/200クロス": _stats(d, h),
            "買って保有": _stats(d, pd.Series(True, index=d.index)),
        }
    return out


def report(symbol: str, result: dict) -> str:
    lines = [f"{symbol}  手数料0.1% + スリッページ0.1% / 次の足の始値で約定"]
    for name, r in result.items():
        lines.append(f"\n[{name}] {r['期間']}")
        for key in ("50/200クロス", "買って保有"):
            s = r[key]
            lines.append(
                f"  {key:<12} 損益 {s['return']:+8.1f}%  最大DD {s['maxdd']:6.1f}%  売買 {s['trades']}回"
            )
    return "\n".join(lines)
