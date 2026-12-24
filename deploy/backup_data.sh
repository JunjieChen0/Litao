#!/usr/bin/env bash
# 在旧服务器上执行：导出数据库、用户上传的图片、会话密钥和 .env，服务无需停止
# 用法：bash backup_data.sh [应用目录，默认 ~/litao]
# 生成的压缩包含有用户数据和邮箱授权码，请勿公开。
set -euo pipefail
umask 077

APP_DIR="${1:-$HOME/litao}"
OUT="$PWD/litao-data-$(date +%Y%m%d-%H%M%S).tar.gz"
PY_BIN="$(command -v python3.11 || command -v python3)"

if [ ! -f "$APP_DIR/server/data/litao.db" ]; then
  echo "找不到 $APP_DIR/server/data/litao.db，请把应用目录作为参数传入。"
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/server/data" "$TMP/server/uploads"

# 数据库是 WAL 模式，直接复制 .db 文件会漏掉最近的写入，所以用 SQLite 备份接口
"$PY_BIN" - "$APP_DIR/server/data/litao.db" "$TMP/server/data/litao.db" <<'PYEOF'
import sqlite3
import sys

src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
assert dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
for table in ("users", "items", "orders"):
    print(table, dst.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
PYEOF

if [ -d "$APP_DIR/server/uploads" ]; then
  cp -R "$APP_DIR/server/uploads/." "$TMP/server/uploads/"
fi
if [ -f "$APP_DIR/server/data/.secret" ]; then
  cp "$APP_DIR/server/data/.secret" "$TMP/server/data/.secret"
fi
if [ -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env" "$TMP/.env"
fi

tar -czf "$OUT" -C "$TMP" .
echo "已导出：$OUT"
