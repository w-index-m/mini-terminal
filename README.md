# mini-terminal

黒地・琥珀色のミニ金融端末 (OpenBB V5 + Textual + vectorbt)。個人の学習用。

## 起動 (GitHub Codespaces / iPad可)
1. Code → Codespaces → Create codespace
2. 準備が終わったら `./serve.sh`
3. 「ポート」タブの 8000 を開く

## 起動 (PC, Python 3.13)
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && openbb-build
cp .env.example .env   # FRED_API_KEY は任意
python app.py          # ブラウザなら ./serve.sh
```

## コマンド
`NVDA GP` チャート / `7203.T BT` バックテスト / `R` 市場再取得 / `Q` 終了

## 注意
- 株価はYahoo Finance (非公式API、個人利用向け、遅延・回数制限あり)
- バックテストは投資判断の根拠にならない。配当は考慮していない場合がある
