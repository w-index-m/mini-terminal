"""黒地・琥珀色のミニ端末。コマンド例: NVDA GP / 7203.T BT / HELP"""
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, Static
from textual_plotext import PlotextPlot

import backtest
import data

MARKETS = {"日経平均": "^N225", "S&P500": "^GSPC", "NASDAQ": "^IXIC", "ドル円": "JPY=X"}
HELP = "NVDA GP = チャート / NVDA BT = バックテスト / 日本株は 7203.T GP / R = 市場を再取得 / Q = 終了"


class Terminal(App):
    CSS = """
    Screen, Input, Static, PlotextPlot { background: #000000; color: #ffb000; }
    Input { border: solid #ffb000; }
    #markets { width: 32; border: solid #ffb000; }
    #chart { height: 2fr; border: solid #ffb000; }
    #result { height: 1fr; border: solid #ffb000; }
    """

    def compose(self) -> ComposeResult:
        yield Input(placeholder=HELP, id="cmd")
        with Horizontal():
            yield Static("市場を取得中...", id="markets")
            with Vertical():
                yield PlotextPlot(id="chart")
                yield Static(HELP, id="result", markup=False)

    def on_mount(self) -> None:
        self.query_one("#cmd").focus()
        self.load_markets()

    def say(self, text: str) -> None:
        self.query_one("#result", Static).update(text)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        parts = event.value.upper().split()
        event.input.value = ""
        if parts == ["Q"]:
            self.exit()
        elif parts == ["R"]:
            self.load_markets()
        elif len(parts) == 2 and parts[1] in ("GP", "BT"):
            self.say(f"{parts[0]} を取得中...")
            self.load_symbol(*parts)
        else:
            self.say(HELP)

    @work(thread=True, exclusive=True, group="markets")
    def load_markets(self) -> None:
        lines = ["市場 (日足・遅延あり)", ""]
        for name, sym in MARKETS.items():
            try:
                c = data.history(sym, years=1)["close"]
                lines.append(f"{name}\n  {c.iloc[-1]:,.2f}  {c.pct_change().iloc[-1]:+.2%}")
            except Exception:
                lines.append(f"{name}\n  取得失敗")
        try:
            y = data.us10y()
            lines.append(f"米10年債\n  {y or 'FRED_API_KEY未設定'}")
        except Exception:
            lines.append("米10年債\n  取得失敗")
        self.call_from_thread(self.query_one("#markets", Static).update, "\n".join(lines))

    @work(thread=True, exclusive=True, group="symbol")
    def load_symbol(self, symbol: str, command: str) -> None:
        try:
            df = data.history(symbol)
            if command == "GP":
                self.call_from_thread(self.draw, symbol, df)
            else:
                self.call_from_thread(self.say, backtest.report(symbol, backtest.run(df)))
        except Exception as e:
            self.call_from_thread(self.say, f"エラー: {e}")

    def draw(self, symbol: str, df) -> None:
        ma50 = df["close"].rolling(50).mean()
        ma200 = df["close"].rolling(200).mean()
        d = df.tail(60)
        widget = self.query_one("#chart", PlotextPlot)
        p = widget.plt
        p.clear_figure()
        p.theme("dark")
        p.date_form("Y-m-d")
        dates = [f"{i:%Y-%m-%d}" for i in d.index]
        p.candlestick(dates, {k.title(): d[k].tolist() for k in ("open", "high", "low", "close")})
        for series, color, label in ((ma50, "orange", "MA50"), (ma200, "cyan", "MA200")):
            s = series.tail(60)
            if s.notna().all():
                p.plot(dates, s.tolist(), color=color, label=label, marker="braille")
        p.title(f"{symbol} 日足")
        widget.refresh()
        self.say(f"{symbol} 終値 {df['close'].iloc[-1]:,.2f} ({df.index[-1]:%Y-%m-%d})")


if __name__ == "__main__":
    Terminal().run()
