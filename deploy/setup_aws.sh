#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_USER="${SUDO_USER:-$(whoami)}"

echo "==> [1/6] Installing Python 3.11, Nginx & tools in $APP_DIR..."
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y python3 python3-venv python3-pip unzip curl nginx
elif command -v dnf >/dev/null 2>&1; then
  DNF_PKGS="python3.11 python3.11-pip unzip nginx"
  command -v curl >/dev/null 2>&1 || DNF_PKGS="$DNF_PKGS curl"
  sudo dnf install -y $DNF_PKGS
elif command -v yum >/dev/null 2>&1; then
  sudo yum install -y python3 python3-pip unzip curl nginx
else
  echo "Unsupported Linux distro: please install python3, pip, venv, unzip, nginx manually."
  exit 1
fi

PY_BIN="$(command -v python3.11 || command -v python3)"
echo "==> [2/6] Creating Python virtualenv ($($PY_BIN --version)) & installing dependencies..."
cd "$APP_DIR"
"$PY_BIN" -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "==> [3/6] Preparing .env (preserving existing file if present)..."
if [ ! -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
fi

echo "==> [4/6] Writing systemd service /etc/systemd/system/litao.service..."
sudo tee /etc/systemd/system/litao.service >/dev/null <<EOF
[Unit]
Description=Litao (NJUST Campus Marketplace) FastAPI Service
After=network.target

[Service]
Type=simple
User=$APP_USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python -m uvicorn server.main:app --host 0.0.0.0 --port 8765
Restart=always
RestartSec=3
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable litao
sudo systemctl restart litao

echo "==> [5/6] Configuring Nginx reverse proxy on port 80..."
if [ -f /etc/nginx/nginx.conf ]; then
  sudo cp -n /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak || true
  sudo "$PY_BIN" - <<'PYEOF'
from pathlib import Path
import re

conf_path = Path("/etc/nginx/nginx.conf")
text = conf_path.read_text(encoding="utf-8")
# Comment out inline default server block on port 80 if AL2023 shipped one inside nginx.conf
pattern = re.compile(r"(\n[ \t]*server\s*\{[^}]*listen\s+80\b[^}]*(?:\{[^}]*\}[^}]*)*\})", re.S)
if re.search(r"listen\s+(?:\[::\]:)?80\b", text):
    lines = text.splitlines()
    out = []
    in_inline_server = False
    brace_depth = 0
    for line in lines:
        stripped = line.strip()
        if not in_inline_server and re.match(r"^server\s*\{", stripped):
            in_inline_server = True
            brace_depth = line.count("{") - line.count("}")
            out.append("# [disabled by setup_aws.sh] " + line)
            continue
        if in_inline_server:
            brace_depth += line.count("{") - line.count("}")
            out.append("# [disabled by setup_aws.sh] " + line)
            if brace_depth <= 0:
                in_inline_server = False
            continue
        out.append(line)
    conf_path.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
fi
sudo rm -f /etc/nginx/sites-enabled/default /etc/nginx/conf.d/default.conf || true
sudo cp "$APP_DIR/deploy/nginx-litao.conf" /etc/nginx/conf.d/litao.conf
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

echo "==> [6/6] Verifying local health endpoints..."
sleep 2
curl -fsS http://127.0.0.1:8765/api/health
echo ""
curl -fsS http://127.0.0.1/api/health
echo ""
echo "================================================================"
echo "Litao backend is running on port 80 (Nginx) and port 8765 (Uvicorn)!"
echo ""
echo "Next steps:"
echo "1) In AWS EC2 Security Group -> Inbound rules, ensure TCP port 80 (and optionally 8765) is allowed."
echo "2) Edit $APP_DIR/.env with your QQ/163 email & SMTP auth code (takes effect immediately, no restart needed):"
echo "   nano $APP_DIR/.env"
echo "   Test real inbox delivery:"
echo "   $APP_DIR/.venv/bin/python $APP_DIR/server/test_smtp.py your_email@njust.edu.cn"
echo "3) Open litao-njust.apk -> connects automatically to http://<YOUR_AWS_PUBLIC_IP>"
echo "================================================================"
