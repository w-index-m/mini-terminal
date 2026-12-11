# 株価アナライザー(Streamlit)

日本株(`.T`)と米国株をまとめて見られる、無料データだけで動く株価解析アプリです。
API キーは不要で、データは Yahoo Finance(yfinance)から取得し 1 時間キャッシュします。

## 機能

| タブ | 内容 |
|---|---|
| 📈 チャート | ローソク足、SMA、ボリンジャーバンド、ゴールデン/デッドクロス表示、出来高、RSI・MACD・ストキャスティクス・MFI |
| 🔀 比較・相関 | 期初=100 の騰落率比較(ベンチマーク重ね)、1か月〜1年リターン・ボラ・シャープ・最大DD・β の一覧、相関ヒートマップ(日次/週次)、2銘柄のローリング相関 |
| 🧪 バックテスト | 移動平均クロス・MACD・RSI逆張り・ボリンジャー逆張り・バイ&ホールド。売買コスト込み、資産推移・ドローダウン・売買記録、シャープ/ソルティノ/カルマー/α/β。パラメータ総当たりを「学習期間 → 検証期間」で確認 |
| 📊 ポートフォリオ | ランダムポートフォリオによる効率的フロンティア、最大シャープ・最小分散・均等配分の配分と資産推移、リスク寄与 |
| 🏢 ファンダメンタル | PER・PBR・ROE・成長率・配当利回り・アナリスト目標株価などの一覧と散布図 |

そのほか:
- 既定ウォッチリスト: フジクラ、アドバンテスト、東京エレクトロン、ディスコ、住友電工、Vertiv、Micron、NVIDIA、Broadcom、TSMC、Coherent、Arista(任意の銘柄を追加可)
- 米国株の円換算(ドル円 `JPY=X`)
- 日米は取引時間がずれるため、相関・ポートフォリオは週次リターンを既定に
- **デモデータモード**: ネットに出られない環境でも合成データで全機能を試せる

## 起動

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

GitHub Codespaces で開くと依存関係の導入と起動まで自動で行うので、「ポート」タブの 8501 を開くだけです。

Streamlit Community Cloud に置く場合は、このリポジトリを指定して `app.py` をメインファイルにするだけです。

(以前このリポジトリにあった Textual/OpenBB 版のミニ端末は削除しました。Git の履歴から戻せます。)

## テスト(オフライン)

```bash
pip install pytest
python -m pytest tests/        # または python tests/smoke_test.py
```

デモデータでアプリ全体を `streamlit.testing` で動かし、全戦略・全指標の切り替えで例外が出ないことを確かめます。

## 構成

```
app.py              画面(タブごと)
lib/data.py         yfinance 取得・キャッシュ・円換算・デモデータ
lib/indicators.py   テクニカル指標(pandas のみ)
lib/backtest.py     戦略・バックテスト・評価指標・パラメータ探索
lib/portfolio.py    効率的フロンティア(ランダム法)・リスク寄与
tests/smoke_test.py オフライン動作確認
```

## 参考にした GitHub プロジェクト

コードは流用しておらず、機能の考え方だけを参考にしています(いずれもリポジトリ上でライセンス表記を確認できなかったため)。

- [IsaacCheng9/quant-trading-strategy-backtester](https://github.com/IsaacCheng9/quant-trading-strategy-backtester): 複数戦略、シャープ/ソルティノ/カルマー、ベンチマーク比 α/β、グリッドサーチと学習・検証分割
- [MarkusMueller-DS/Stocks-Analysis-Dashboard](https://github.com/MarkusMueller-DS/Stocks-Analysis-Dashboard): RSI・MACD・MFI・ボリンジャー、ゴールデン/デッドクロス表示のアイデア
- [donbowen/portfolio-frontier-streamlit-dashboard](https://github.com/donbowen/portfolio-frontier-streamlit-dashboard): 効率的フロンティアと接点ポートフォリオの表示

## 注意

- バックテストとポートフォリオ最適化は過去データでの検証です。将来の成績を保証しません。
- yfinance は Yahoo Finance の非公式ラッパーです。仕様変更やアクセス制限で一時的に取得できないことがあります。
- 日本株のファンダメンタル項目は欠けることがあります。
