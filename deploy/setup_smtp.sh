#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${LITAO_APP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
ENV_FILE="$APP_DIR/.env"
EXAMPLE_FILE="$APP_DIR/.env.example"
PY_BIN="$APP_DIR/.venv/bin/python"
if [ ! -x "$PY_BIN" ]; then
  PY_BIN="$(command -v python3.11 || command -v python3)"
fi

MODE="interactive"
if [ "${1:-}" = "--stdin" ]; then
  MODE="stdin"
fi

if [ "$MODE" = "interactive" ]; then
  echo "================================================================"
  echo "  理淘（Litao）SMTP 真实邮箱授权向导"
  echo "================================================================"
  echo "请选择发信邮箱类型："
  echo "  1) QQ 邮箱  (smtp.qq.com : 465 SSL，推荐)"
  echo "  2) 163 邮箱 (smtp.163.com : 465 SSL)"
  echo "  3) 自定义 SMTP 服务器"
  read -r -p "请输入选项 [默认 1]: " CHOICE
  CHOICE="${CHOICE:-1}"

  case "$CHOICE" in
    1)
      SMTP_HOST="smtp.qq.com"
      SMTP_PORT="465"
      SMTP_USE_SSL="true"
      ;;
    2)
      SMTP_HOST="smtp.163.com"
      SMTP_PORT="465"
      SMTP_USE_SSL="true"
      ;;
    3)
      read -r -p "SMTP 主机 (如 smtp.qq.com): " SMTP_HOST
      read -r -p "SMTP 端口 [465]: " SMTP_PORT
      SMTP_PORT="${SMTP_PORT:-465}"
      read -r -p "使用 SSL? (true/false) [true]: " SMTP_USE_SSL
      SMTP_USE_SSL="${SMTP_USE_SSL:-true}"
      ;;
    *)
      echo "无效选项：$CHOICE"
      exit 1
      ;;
  esac

  read -r -p "请输入发信邮箱地址 (例如 123456@qq.com): " SMTP_USER
  read -r -s -p "请输入 16 位 SMTP 授权码 (输入不回显，自动去空格): " SMTP_PASS_RAW
  echo ""
  SMTP_PASS="${SMTP_PASS_RAW//[[:space:]]/}"
  read -r -p "发件人显示名称 [理淘 Litao]: " SMTP_FROM_NAME
  SMTP_FROM_NAME="${SMTP_FROM_NAME:-理淘 Litao}"
  read -r -p "测试收件邮箱 (推荐填你的 @njust.edu.cn，直接回车跳过测试): " TEST_TO
else
  JSON_PAYLOAD="$(cat)"
  eval "$("$PY_BIN" - "$JSON_PAYLOAD" <<'PYEOF'
import json, shlex, sys
data = json.loads(sys.argv[1])
fields = {
    "SMTP_HOST": str(data.get("host", "smtp.qq.com")).strip(),
    "SMTP_PORT": str(data.get("port", "465")).strip(),
    "SMTP_USE_SSL": str(data.get("use_ssl", "true")).strip().lower(),
    "SMTP_USER": str(data.get("user", "")).strip(),
    "SMTP_PASS": "".join(str(data.get("pass", "")).split()),
    "SMTP_FROM_NAME": str(data.get("from_name", "理淘 Litao")).strip() or "理淘 Litao",
    "TEST_TO": str(data.get("test_to", "")).strip(),
}
for k, v in fields.items():
    print(f"{k}={shlex.quote(v)}")
PYEOF
)"
fi

if [ -z "${SMTP_HOST:-}" ] || [ -z "${SMTP_USER:-}" ] || [ -z "${SMTP_PASS:-}" ]; then
  echo "错误：SMTP 主机、邮箱地址或授权码不能为空。"
  exit 1
fi

export LITAO_CFG_ENV="$ENV_FILE"
export LITAO_CFG_EXAMPLE="$EXAMPLE_FILE"
export LITAO_SMTP_HOST="$SMTP_HOST"
export LITAO_SMTP_PORT="$SMTP_PORT"
export LITAO_SMTP_SSL="$SMTP_USE_SSL"
export LITAO_SMTP_USER="$SMTP_USER"
export LITAO_SMTP_PASS="$SMTP_PASS"
export LITAO_SMTP_FROM="$SMTP_FROM_NAME"

"$PY_BIN" - <<'PYEOF'
import os
from pathlib import Path

env_path = Path(os.environ["LITAO_CFG_ENV"])
example_path = Path(os.environ["LITAO_CFG_EXAMPLE"])

if env_path.exists():
    lines = env_path.read_text(encoding="utf-8").splitlines()
elif example_path.exists():
    lines = example_path.read_text(encoding="utf-8").splitlines()
else:
    lines = ["APP_SECRET=change-this-to-a-random-long-secret"]

updates = {
    "SMTP_HOST": os.environ["LITAO_SMTP_HOST"],
    "SMTP_PORT": os.environ["LITAO_SMTP_PORT"],
    "SMTP_USE_SSL": os.environ["LITAO_SMTP_SSL"],
    "SMTP_USER": os.environ["LITAO_SMTP_USER"],
    "SMTP_PASS": os.environ["LITAO_SMTP_PASS"],
    "SMTP_FROM_NAME": os.environ["LITAO_SMTP_FROM"],
}

seen = set()
out = []
for raw in lines:
    stripped = raw.strip()
    check = stripped[1:].strip() if stripped.startswith("#") else stripped
    matched_key = None
    if "=" in check:
        k = check.split("=", 1)[0].strip()
        if k in updates:
            matched_key = k
    if matched_key:
        if matched_key not in seen:
            out.append(f"{matched_key}={updates[matched_key]}")
            seen.add(matched_key)
        continue
    out.append(raw)

for k, v in updates.items():
    if k not in seen:
        out.append(f"{k}={v}")

env_path.parent.mkdir(parents=True, exist_ok=True)
env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF

chmod 600 "$ENV_FILE"
echo "==> 已安全写入 $ENV_FILE (权限 600，自动热生效，无需重启服务)"

if [ "${LITAO_SKIP_VERIFY:-0}" = "1" ]; then
  echo "==> 已跳过在线验证 (LITAO_SKIP_VERIFY=1)"
  exit 0
fi

echo "==> 检查健康接口..."
curl -fsS "http://127.0.0.1:${LITAO_PORT:-8080}/api/health" || curl -fsS http://127.0.0.1/api/health || curl -fsS http://127.0.0.1:8765/api/health || true
echo ""

if [ -n "${TEST_TO:-}" ]; then
  echo "==> 正在向 $TEST_TO 发送真实测试验证码邮件..."
  "$PY_BIN" "$APP_DIR/server/test_smtp.py" "$TEST_TO"
fi
