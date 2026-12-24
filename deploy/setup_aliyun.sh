#!/usr/bin/env bash
# 理淘（Litao）阿里云 ECS / 轻量应用服务器一键部署
# 支持 Alibaba Cloud Linux 3、Ubuntu 22.04 / 24.04 / 26.04、Debian 12
# 用法：在解压后的代码目录执行  sudo bash deploy/setup_aliyun.sh
# 后端直接监听 8080 端口（可用环境变量 LITAO_PORT 修改），不使用 Nginx，不占用 80 端口。
# 重复执行即为升级代码：.env、数据库和用户上传的图片都会保留。
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="${LITAO_APP_DIR:-/opt/litao}"
APP_USER="litao"
PORT="${LITAO_PORT:-8080}"
PIP_INDEX="${PIP_INDEX_URL:-https://mirrors.aliyun.com/pypi/simple/}"

if [ "$(id -u)" -ne 0 ]; then
  echo "请用 root 执行：sudo bash deploy/setup_aliyun.sh"
  exit 1
fi

# 端口被其他程序占用时直接退出，不做任何改动（litao 自己占用属于正常升级）
LISTENERS="$(ss -ltnpH "sport = :$PORT")"
LITAO_PID="$(systemctl show litao -p MainPID --value 2>/dev/null || true)"
if [ -n "$LISTENERS" ] && ! grep -q "pid=${LITAO_PID:-0}," <<<"$LISTENERS"; then
  echo "端口 $PORT 已被其他程序占用，未做任何改动："
  echo "$LISTENERS"
  echo "可换一个端口：sudo LITAO_PORT=<端口> bash deploy/setup_aliyun.sh"
  exit 1
fi

echo "==> [1/5] 安装 Python 等依赖..."
if command -v apt-get >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y python3 python3-venv python3-pip curl
elif command -v yum >/dev/null 2>&1; then
  yum install -y python3.11 python3.11-pip curl
else
  echo "不支持的系统，请使用 Alibaba Cloud Linux 3 或 Ubuntu 22.04 / 24.04 / 26.04。"
  exit 1
fi

PY_BIN="$(command -v python3.11 || command -v python3)"
if ! "$PY_BIN" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "需要 Python 3.10 以上，当前为 $("$PY_BIN" --version)。请换用 Alibaba Cloud Linux 3 或 Ubuntu 22.04 / 24.04 / 26.04。"
  exit 1
fi

echo "==> [2/5] 安装代码到 $APP_DIR..."
id "$APP_USER" >/dev/null 2>&1 || useradd --system --home-dir "$APP_DIR" --shell "$(command -v nologin || echo /bin/false)" "$APP_USER"
mkdir -p "$APP_DIR"
if [ "$SRC_DIR" != "$APP_DIR" ]; then
  for item in server design deploy downloads requirements.txt .env.example; do
    if [ -e "$SRC_DIR/$item" ]; then
      cp -R "$SRC_DIR/$item" "$APP_DIR/"
    fi
  done
fi
mkdir -p "$APP_DIR/server/data" "$APP_DIR/server/uploads" "$APP_DIR/downloads"

echo "==> [3/5] 创建虚拟环境（$("$PY_BIN" --version)），从 $PIP_INDEX 安装依赖..."
"$PY_BIN" -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -i "$PIP_INDEX" -r "$APP_DIR/requirements.txt"

if [ ! -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
fi
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
chmod 600 "$APP_DIR/.env"
chmod 700 "$APP_DIR/server/data"

echo "==> [4/5] 注册 systemd 服务 litao..."
cat > /etc/systemd/system/litao.service <<UNIT
[Unit]
Description=Litao (NJUST Campus Marketplace) FastAPI Service
After=network.target

[Service]
Type=simple
User=$APP_USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python -m uvicorn server.main:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable litao
systemctl restart litao

echo "==> [5/5] 健康检查..."
for _ in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:$PORT/api/health" 2>/dev/null; then
    echo ""
    echo "部署完成。接下来："
    echo "1) 阿里云控制台：ECS 在「安全组」入方向放行 TCP ${PORT}；轻量应用服务器在「防火墙」放行 TCP ${PORT}。"
    echo "2) 迁移旧数据：  sudo bash $APP_DIR/deploy/restore_data.sh <litao-data-*.tar.gz>"
    echo "3) 配置邮箱发信：sudo bash $APP_DIR/deploy/setup_smtp.sh"
    echo "4) 浏览器访问：  http://<服务器公网IP>:$PORT/home.html"
    exit 0
  fi
  sleep 1
done
echo "服务没有正常响应，最近日志："
journalctl -u litao -n 40 --no-pager || true
exit 1
