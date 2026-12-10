#!/usr/bin/env bash
# ブラウザで開く。Codespacesでは転送URLを自動指定する(ポートはPrivateのまま使う)
cd "$(dirname "$0")"
if [ -n "$CODESPACE_NAME" ]; then
  exec textual serve -p 8000 -u "https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}" "python app.py"
fi
exec textual serve -p 8000 "python app.py"
