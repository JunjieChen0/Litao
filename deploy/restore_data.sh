#!/usr/bin/env bash
# 在阿里云服务器上执行：导入 backup_data.sh 生成的压缩包
# 用法：sudo bash restore_data.sh litao-data-xxxx.tar.gz
# 现有数据会先备份到 <应用目录>/backup-<时间>/。
set -euo pipefail
umask 077

ARCHIVE="${1:?用法：sudo bash restore_data.sh litao-data-xxxx.tar.gz}"
APP_DIR="${LITAO_APP_DIR:-/opt/litao}"
APP_USER="litao"

if [ "$(id -u)" -ne 0 ]; then
  echo "请用 root 执行：sudo bash restore_data.sh ..."
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
tar -xzf "$ARCHIVE" -C "$TMP" --no-same-owner
if [ ! -f "$TMP/server/data/litao.db" ]; then
  echo "压缩包里没有 server/data/litao.db，未做任何改动。"
  exit 1
fi

BACKUP="$APP_DIR/backup-$(date +%Y%m%d-%H%M%S)"
systemctl stop litao
mkdir -p "$BACKUP"
mv "$APP_DIR/server/data" "$APP_DIR/server/uploads" "$BACKUP/"
cp -p "$APP_DIR/.env" "$BACKUP/.env"

cp -R "$TMP/server/data" "$TMP/server/uploads" "$APP_DIR/server/"
if [ -f "$TMP/.env" ]; then
  cp "$TMP/.env" "$APP_DIR/.env"
fi
chown -R "$APP_USER:$APP_USER" "$APP_DIR/server/data" "$APP_DIR/server/uploads" "$APP_DIR/.env" "$BACKUP"
chmod 600 "$APP_DIR/.env"
systemctl start litao

for _ in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:${LITAO_PORT:-8080}/api/health" 2>/dev/null; then
    echo ""
    echo "导入完成。导入前的数据保存在 $BACKUP"
    exit 0
  fi
  sleep 1
done
echo "服务没有正常响应，请查看：journalctl -u litao -n 40。导入前的数据在 $BACKUP"
exit 1
