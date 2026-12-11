"""株価アナライザー — Streamlit アプリ

起動:  streamlit run app.py
データ: Yahoo Finance(yfinance、API キー不要)。サイドバーの「デモデータ」で
        ネット接続なしでも全機能を試せる。
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from lib import backtest as bt
from lib import data
from lib import indicators as ind
from lib import portfolio as pf

st.set_page_config(page_title="株価アナライザー", page_icon="📈", layout="wide")

PCT = "{:.1%}"
NUM = "{:.2f}"


def _sign_color(v) -> str:
    """プラスは赤、マイナスは青(日本の株価表示の慣習)。"""
    if isinstance(v, (int, float)) and not np.isnan(v):
        return "color: #d62728" if v > 0 else "color: #1f77b4" if v < 0 else ""
    return ""


def fmt_metrics(m: dict) -> dict:
    ratio_keys = {"シャープレシオ", "ソルティノレシオ", "カルマーレシオ", "ベータ", "インフォメーションレシオ"}
    out = {}
    for k, v in m.items():
        if v is None or (isinstance(v, float) and np.isnan(v)):
            out[k] = "—"
        else:
            out[k] = NUM.format(v) if k in ratio_keys else PCT.format(v)
    return out


# ================================================================ サイドバー
with st.sidebar:
    st.title("📈 株価アナライザー")
    demo = st.toggle("デモデータで動かす(オフライン)", value=False, key="demo",
                     help="Yahoo Finance に届かない環境でも、合成データで全機能を試せます。")
    options = list(data.WATCHLIST)
    picked = st.multiselect("ウォッチリスト", options, default=data.DEFAULT_SELECTION,
                            format_func=data.label)
    extra = st.text_input("銘柄を追加(カンマ区切り)", placeholder="例: 7203.T, AAPL")
    tickers = list(dict.fromkeys(picked + [t.strip().upper() for t in extra.split(",") if t.strip()]))

    period = st.select_slider("期間", options=["1年", "2年", "3年", "5年", "10年"], value="3年")
    end = date.today() + timedelta(days=1)
    start = end - timedelta(days=365 * int(period.rstrip("年")) + 1)

    bench = st.selectbox("ベンチマーク", list(data.BENCHMARKS), format_func=data.label)
    jpy = st.checkbox("米国株を円換算する(比較・ポートフォリオ)", value=False, key="jpy",
                      help="ドル建て銘柄をドル円(JPY=X)で円に直してから比較します。")
    st.caption("データ: Yahoo Finance(yfinance)。1時間キャッシュ。投資判断はご自身で。")

if not tickers:
    st.info("サイドバーで銘柄を1つ以上選んでください。")
    st.stop()

with st.spinner("株価を取得中…"):
    closes, failed = data.load_closes(tickers, start, end, demo)
if failed:
    st.warning("取得できなかった銘柄: " + ", ".join(failed)
               + "(コードの誤り、またはネットワークの制限の可能性があります)")
if closes.empty:
    st.error("株価を1件も取得できませんでした。ネット接続を確認するか、サイドバーの「デモデータ」をオンにしてください。")
    st.stop()
tickers = list(closes.columns)
if demo:
    st.info("デモデータ(合成した株価)を表示中です。実際の株価ではありません。")

tab_chart, tab_cmp, tab_bt, tab_pf, tab_fund = st.tabs(
    ["📈 チャート", "🔀 比較・相関", "🧪 バックテスト", "📊 ポートフォリオ", "🏢 ファンダメンタル"])

# ================================================================ チャート
with tab_chart:
    c1, c2 = st.columns([1, 3])
    with c1:
        tk = st.selectbox("銘柄", tickers, format_func=data.label, key="chart_tk")
        ma_list = st.multiselect("移動平均(SMA)", [5, 25, 50, 75, 100, 200], default=[25, 75])
        show_bb = st.checkbox("ボリンジャーバンド(20日, ±2σ)", value=True)
        show_cross = st.checkbox("ゴールデン/デッドクロスを表示", value=True,
                                 help="選んだ移動平均のうち短期と長期の2本で判定")
        lower = st.radio("下段の指標", ["RSI", "MACD", "ストキャスティクス", "MFI"], horizontal=True)
    df = data.load_ohlcv(tk, start, end, demo)
    close = df["Close"]

    with c2:
        last, prev = close.iloc[-1], close.iloc[-2] if len(close) > 1 else close.iloc[-1]
        hi52 = close.iloc[-252:].max()
        r = ind.rsi(close).iloc[-1]
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("終値", f"{last:,.2f}", PCT.format(last / prev - 1))
        m2.metric("1か月", PCT.format(last / close.iloc[-22] - 1) if len(close) > 22 else "—")
        m3.metric("1年", PCT.format(last / close.iloc[-252] - 1) if len(close) > 252 else "—")
        m4.metric("52週高値から", PCT.format(last / hi52 - 1))
        m5.metric("RSI(14)", "—" if np.isnan(r) else f"{r:.0f}")

        fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.03,
                            row_heights=[0.6, 0.15, 0.25])
        fig.add_trace(go.Candlestick(x=df.index, open=df["Open"], high=df["High"], low=df["Low"],
                                     close=close, name=tk, increasing_line_color="#d62728",
                                     decreasing_line_color="#1f77b4"), row=1, col=1)
        for n in ma_list:
            fig.add_trace(go.Scatter(x=df.index, y=ind.sma(close, n), name=f"SMA{n}",
                                     line=dict(width=1.2)), row=1, col=1)
        if show_bb:
            bb = ind.bollinger(close)
            fig.add_trace(go.Scatter(x=df.index, y=bb["upper"], name="BB +2σ",
                                     line=dict(width=0.8, dash="dot", color="gray")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=bb["lower"], name="BB −2σ", fill="tonexty",
                                     fillcolor="rgba(128,128,128,0.08)",
                                     line=dict(width=0.8, dash="dot", color="gray")), row=1, col=1)
        if show_cross and len(ma_list) >= 2:
            f_n, s_n = min(ma_list), max(ma_list)
            cx = ind.crosses(ind.sma(close, f_n), ind.sma(close, s_n))
            for kind, sym, col in [("ゴールデンクロス", "triangle-up", "#d4a017"),
                                   ("デッドクロス", "triangle-down", "black")]:
                d = cx[cx["type"] == kind].index
                fig.add_trace(go.Scatter(x=d, y=close.reindex(d), mode="markers", name=kind,
                                         marker=dict(symbol=sym, size=11, color=col)), row=1, col=1)
        colors = np.where(close.diff() >= 0, "#d62728", "#1f77b4")
        fig.add_trace(go.Bar(x=df.index, y=df["Volume"], name="出来高", marker_color=colors,
                             showlegend=False), row=2, col=1)
        if lower == "RSI":
            fig.add_trace(go.Scatter(x=df.index, y=ind.rsi(close), name="RSI14"), row=3, col=1)
            for y in (30, 70):
                fig.add_hline(y=y, line_dash="dash", line_color="gray", row=3, col=1)
        elif lower == "MACD":
            m = ind.macd(close)
            fig.add_trace(go.Bar(x=df.index, y=m["hist"], name="ヒストグラム",
                                 marker_color="lightgray"), row=3, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=m["macd"], name="MACD"), row=3, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=m["signal"], name="シグナル"), row=3, col=1)
        elif lower == "ストキャスティクス":
            s = ind.stochastic(df)
            fig.add_trace(go.Scatter(x=df.index, y=s["%K"], name="%K"), row=3, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=s["%D"], name="%D"), row=3, col=1)
            for y in (20, 80):
                fig.add_hline(y=y, line_dash="dash", line_color="gray", row=3, col=1)
        else:
            fig.add_trace(go.Scatter(x=df.index, y=ind.mfi(df), name="MFI14"), row=3, col=1)
            for y in (20, 80):
                fig.add_hline(y=y, line_dash="dash", line_color="gray", row=3, col=1)
        fig.update_layout(height=720, xaxis_rangeslider_visible=False, margin=dict(t=20, b=10),
                          legend=dict(orientation="h", y=1.02))
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        st.plotly_chart(fig, width="stretch")

# ================================================================ 比較・相関
with tab_cmp:
    cmp_closes = data.to_jpy(closes, start, end, demo) if jpy else closes
    bclose = data.load_ohlcv(bench, start, end, demo).get("Close", pd.Series(dtype=float))
    norm = cmp_closes.ffill().dropna()
    norm = norm / norm.iloc[0] * 100
    st.subheader("騰落率の比較(期初=100)" + ("・円換算" if jpy else ""))
    fig = px.line(norm, labels={"value": "指数", "index": "", "variable": "銘柄"})
    if not bclose.empty:
        b = bclose.reindex(norm.index).ffill().dropna()
        if not b.empty:
            fig.add_trace(go.Scatter(x=b.index, y=b / b.iloc[0] * 100, name=data.label(bench),
                                     line=dict(color="black", dash="dash")))
    fig.update_layout(height=420, margin=dict(t=10))
    st.plotly_chart(fig, width="stretch")

    st.subheader("パフォーマンス一覧")
    bret = bclose.pct_change() if not bclose.empty else None
    rows = []
    for t in cmp_closes.columns:
        s = cmp_closes[t].dropna()
        m = bt.metrics(s.pct_change().dropna(), bret)

        def back(n):
            return s.iloc[-1] / s.iloc[-n - 1] - 1 if len(s) > n else np.nan
        rows.append({"銘柄": data.label(t), "1か月": back(21), "3か月": back(63),
                     "6か月": back(126), "1年": back(252), "期間全体": m.get("累積リターン"),
                     "年率ボラ": m.get("年率ボラティリティ"), "シャープ": m.get("シャープレシオ"),
                     "最大DD": m.get("最大ドローダウン"), "ベータ": m.get("ベータ")})
    perf = pd.DataFrame(rows).set_index("銘柄")
    pct_cols = ["1か月", "3か月", "6か月", "1年", "期間全体", "年率ボラ", "最大DD"]
    st.dataframe(perf.style.format({**{c: PCT for c in pct_cols}, "シャープ": NUM, "ベータ": NUM},
                                   na_rep="—")
                 .map(_sign_color, subset=pct_cols[:5]),
                 width="stretch")

    st.subheader("相関")
    freq = st.radio("リターンの単位", ["週次", "日次"], horizontal=True,
                    help="東証と米国市場は取引時間がずれるため、日米をまたぐ相関は週次のほうが実態に近くなります。")
    rets = pf.returns(cmp_closes, "W" if freq == "週次" else "D")
    if rets.shape[1] >= 2:
        corr = rets.corr()
        cfig = px.imshow(corr, text_auto=".2f", color_continuous_scale="RdBu_r", zmin=-1, zmax=1,
                         aspect="auto")
        cfig.update_layout(height=420, margin=dict(t=10))
        st.plotly_chart(cfig, width="stretch")
        a, b2, w = st.columns(3)
        x = a.selectbox("銘柄A", rets.columns, index=0, format_func=data.label)
        y = b2.selectbox("銘柄B", rets.columns, index=1, format_func=data.label)
        win = w.slider("ローリング期間", 8, 104 if freq == "週次" else 250,
                       26 if freq == "週次" else 60)
        roll = rets[x].rolling(win).corr(rets[y])
        st.plotly_chart(px.line(roll, labels={"value": "相関", "index": ""}).update_layout(
            height=280, showlegend=False, margin=dict(t=10)), width="stretch")
    else:
        st.info("相関を見るには2銘柄以上が必要です。")

# ================================================================ バックテスト
with tab_bt:
    st.caption("ロングのみ。当日終値でシグナルを判定し、翌営業日から保有します。売買ごとに片道コストを差し引きます。")
    c1, c2 = st.columns([1, 3])
    with c1:
        bt_tk = st.selectbox("銘柄", tickers, format_func=data.label, key="bt_tk")
        strat = st.selectbox("戦略", list(bt.STRATEGIES), key="bt_strat")
        func, defaults = bt.STRATEGIES[strat]
        params = {}
        for k, v in defaults.items():
            if isinstance(v, float):
                params[k] = st.number_input(k, value=v, step=0.5)
            else:
                params[k] = int(st.number_input(k, value=v, step=1, min_value=1))
        cost = st.number_input("片道コスト(bps)", value=10.0, step=5.0, min_value=0.0)
    s = closes[bt_tk].dropna()
    res = bt.run(s, func(s, **params), cost)
    _b = data.load_ohlcv(bench, start, end, demo).get("Close")
    bench_ret = _b.pct_change() if _b is not None else None
    m_strat = bt.metrics(res["strat_ret"], bench_ret)
    m_bh = bt.metrics(res["asset_ret"], bench_ret)
    with c2:
        efig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.7, 0.3],
                             vertical_spacing=0.04)
        efig.add_trace(go.Scatter(x=res.index, y=res["equity"], name=strat), row=1, col=1)
        efig.add_trace(go.Scatter(x=res.index, y=res["bh_equity"], name="バイ&ホールド",
                                  line=dict(dash="dash", color="gray")), row=1, col=1)
        ent = res.index[res["position"].diff() > 0]
        ext = res.index[res["position"].diff() < 0]
        efig.add_trace(go.Scatter(x=ent, y=res["equity"].reindex(ent), mode="markers", name="買い",
                                  marker=dict(symbol="triangle-up", color="#d62728", size=9)), row=1, col=1)
        efig.add_trace(go.Scatter(x=ext, y=res["equity"].reindex(ext), mode="markers", name="売り",
                                  marker=dict(symbol="triangle-down", color="#1f77b4", size=9)), row=1, col=1)
        efig.add_trace(go.Scatter(x=res.index, y=bt.drawdown(res["equity"]), name="ドローダウン",
                                  fill="tozeroy", line=dict(color="#d62728", width=0.8)), row=2, col=1)
        efig.update_yaxes(tickformat=".0%", row=2, col=1)
        efig.update_layout(height=520, margin=dict(t=10), legend=dict(orientation="h", y=1.05))
        st.plotly_chart(efig, width="stretch")
    mt = pd.DataFrame({f"戦略: {strat}": fmt_metrics(m_strat), "比較: バイ&ホールド": fmt_metrics(m_bh)})
    mt.loc["保有比率"] = [PCT.format(res["position"].mean()), "100.0%"]
    mt.loc["売買回数"] = [f"{int((res['position'].diff() > 0).sum())}", "—"]
    cA, cB = st.columns([1, 1])
    cA.dataframe(mt, width="stretch")
    tl = bt.trades(res)
    if not tl.empty:
        cB.dataframe(tl.style.format({"損益率": PCT}), width="stretch", height=360)

    if strat in bt.GRIDS:
        with st.expander("パラメータ探索(学習期間で最適化 → 検証期間で確認)"):
            ratio = st.slider("学習期間の割合", 0.5, 0.9, 0.7, 0.05)
            if st.button("探索する"):
                g = bt.grid_search(s, strat, cost, ratio)
                pct = ["学習 CAGR", "検証 CAGR", "検証 最大DD"]
                st.dataframe(g.head(20).style.format(
                    {**{c: PCT for c in pct}, "学習 シャープ": NUM, "検証 シャープ": NUM}, na_rep="—"),
                    width="stretch")
                st.caption("学習期間で一番よかった設定が検証期間でも通用するかを見るための表です。"
                           "学習と検証の差が大きい設定は過剰最適化の疑いがあります。")

# ================================================================ ポートフォリオ
with tab_pf:
    sel = st.multiselect("対象銘柄", tickers, default=tickers, format_func=data.label, key="pf_sel")
    c1, c2, c3 = st.columns(3)
    rf = c1.number_input("無リスク金利(年率 %)", value=0.5, step=0.25) / 100
    n_sim = c2.select_slider("試行回数", [1000, 3000, 5000, 10000], value=5000)
    pf_freq = c3.radio("リターンの単位", ["週次", "日次"], horizontal=True, key="pf_freq")
    if len(sel) < 2:
        st.info("2銘柄以上を選んでください。")
    else:
        base = data.to_jpy(closes[sel], start, end, demo) if jpy else closes[sel]
        rets = pf.returns(base, "W" if pf_freq == "週次" else "D")
        sims = pf.random_portfolios(rets, n_sim, rf)
        picks = pf.best(sims, sel)
        ffig = px.scatter(sims, x="リスク", y="リターン", color="シャープ",
                          color_continuous_scale="Viridis", opacity=0.6)
        for name, row in picks.items():
            ffig.add_trace(go.Scatter(x=[row["リスク"]], y=[row["リターン"]], mode="markers+text",
                                      text=[name], textposition="top center", name=name,
                                      marker=dict(size=14, symbol="star", line=dict(width=1, color="black"))))
        ffig.update_layout(height=460, xaxis_tickformat=".0%", yaxis_tickformat=".0%", margin=dict(t=10))
        st.plotly_chart(ffig, width="stretch")

        wt = pd.DataFrame({k: v[sel] for k, v in picks.items()})
        wt.index = [data.label(t) for t in wt.index]
        summary = pd.DataFrame({k: v[["リターン", "リスク", "シャープ"]] for k, v in picks.items()})
        cA, cB = st.columns(2)
        cA.markdown("**配分**")
        cA.dataframe(wt.style.format(PCT), width="stretch")
        cA.dataframe(summary.style.format("{:.2f}"), width="stretch")
        choice = cB.radio("資産推移を見る配分", list(picks), horizontal=True)
        eq = pd.DataFrame({k: pf.equity(rets, v[sel].astype(float)) for k, v in picks.items()})
        cB.plotly_chart(px.line(eq, labels={"value": "資産(初期=1)", "index": ""}).update_layout(
            height=300, margin=dict(t=10)), width="stretch")
        rc = pf.risk_contribution(rets, picks[choice][sel].astype(float))
        rc.index = [data.label(t) for t in rc.index]
        cB.plotly_chart(px.bar(rc, labels={"value": "リスク寄与", "index": ""}).update_layout(
            height=260, showlegend=False, yaxis_tickformat=".0%", margin=dict(t=10)), width="stretch")
        st.caption("過去データで決めた配分を同じ過去データで評価しているので、資産推移は実力より良く見えます(参考値)。"
                   + ("" if jpy else " 円換算オフのため、各銘柄は現地通貨建てのリターンです。"))

# ================================================================ ファンダメンタル
with tab_fund:
    st.caption("Yahoo Finance の企業情報。日本株は項目が欠けることがあります。")
    with st.spinner("企業情報を取得中…"):
        infos = {t: data.load_info(t, demo) for t in tickers}
    fd = pd.DataFrame(infos).T.rename(columns=data.INFO_FIELDS)
    fd.index = [data.label(t) for t in fd.index]

    def _num(x):
        return pd.to_numeric(x, errors="coerce")
    for col in fd.columns:
        if col not in ("銘柄名", "セクター", "業種", "通貨", "アナリスト推奨"):
            fd[col] = _num(fd[col])
    if "時価総額" in fd:
        fd["時価総額"] = fd["時価総額"] / 1e9
        fd = fd.rename(columns={"時価総額": "時価総額(十億, 現地通貨)"})
    pct_cols = ["ROE", "純利益率", "売上成長率(前年比)", "利益成長率(前年比)"]
    fmt = {c: PCT for c in pct_cols if c in fd}
    fmt.update({c: "{:,.2f}" for c in fd.columns
                if c not in fmt and c not in ("銘柄名", "セクター", "業種", "通貨", "アナリスト推奨")})
    if "配当利回り" in fd:
        fmt["配当利回り"] = "{:.2f}%"
    st.dataframe(fd.style.format(fmt, na_rep="—"), width="stretch")

    num_cols = [c for c in ["PER(予想)", "PER(実績)", "PBR", "ROE", "売上成長率(前年比)"] if c in fd]
    if len(num_cols) >= 2:
        a, b2 = st.columns(2)
        xc = a.selectbox("横軸", num_cols, index=0)
        yc = b2.selectbox("縦軸", num_cols, index=min(3, len(num_cols) - 1))
        sc = fd[[xc, yc]].dropna()
        if not sc.empty:
            st.plotly_chart(px.scatter(sc, x=xc, y=yc, text=sc.index).update_traces(
                textposition="top center").update_layout(height=420, margin=dict(t=10)),
                width="stretch")
