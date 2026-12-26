#!/usr/bin/env bash
# 理淘（Litao）：用 Let's Encrypt 的 IP 证书开启 HTTPS（Ubuntu / Debian）
# 用法：sudo bash deploy/setup_https.sh <公网IP>
# 前提：安全组已放行 TCP 80 和 443；后端已由 setup_aliyun.sh 部署在 8080 端口。
# 执行即表示同意 Let's Encrypt 订阅者协议：https://letsencrypt.org/repository/
# IP 证书有效期只有约 6 天，由 litao-cert-renew.timer 自动续期，因此 80 端口要一直开放。
set -euo pipefail

IP="${1:?用法：sudo bash deploy/setup_https.sh <公网IP>}"
PORT="${LITAO_PORT:-8080}"
PIP_INDEX="${PIP_INDEX_URL:-https://mirrors.aliyun.com/pypi/simple/}"
CERTBOT_DIR=/opt/certbot
WEBROOT=/var/www/litao-acme
SITE=/etc/nginx/conf.d/litao.conf
CERT=/etc/letsencrypt/live/litao

if [ "$(id -u)" -ne 0 ]; then
  echo "请用 root 执行"
  exit 1
fi

# 其他项目若用 certbot standalone 续期，会因 80 端口被 Nginx 占用而失败，需先改成 webroot
if grep -ls "authenticator = standalone" /etc/letsencrypt/renewal/*.conf 2>/dev/null; then
  echo "以上证书使用 standalone 方式续期，与 Nginx 冲突。请先改为 webroot 再运行本脚本："
  echo "  $CERTBOT_DIR/bin/certbot reconfigure --cert-name <名称> --authenticator webroot -w $WEBROOT"
  exit 1
fi

echo "==> [1/4] 安装 Nginx 和 certbot..."
apt-get update -q
apt-get install -y -q nginx python3-venv
# 系统源里的 certbot 版本较旧，不支持 IP 证书
[ -x "$CERTBOT_DIR/bin/pip" ] || python3 -m venv "$CERTBOT_DIR"
"$CERTBOT_DIR/bin/pip" install -q -i "$PIP_INDEX" "certbot>=5.4"
mkdir -p "$WEBROOT"
rm -f /etc/nginx/sites-enabled/default

write_http_site() { # $1：非验证请求的处理方式
  cat > "$SITE" <<NGINX
server {
    listen 80 default_server;
    location /.well-known/acme-challenge/ { root $WEBROOT; }
    location / { $1 }
}
NGINX
}

echo "==> [2/4] 签发证书..."
if [ ! -e "$CERT/fullchain.pem" ]; then
  write_http_site "return 404;"
  nginx -t
  systemctl reload-or-restart nginx
fi
"$CERTBOT_DIR/bin/certbot" certonly --non-interactive --agree-tos --register-unsafely-without-email \
  --webroot -w "$WEBROOT" --ip-address "$IP" --preferred-profile shortlived \
  --cert-name litao --keep-until-expiring \
  --deploy-hook "systemctl reload nginx"

echo "==> [3/4] 配置 HTTPS..."
write_http_site "return 301 https://\$host\$request_uri;"
cat >> "$SITE" <<NGINX
server {
    listen 443 ssl default_server;
    ssl_certificate $CERT/fullchain.pem;
    ssl_certificate_key $CERT/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:$PORT;
        proxy_set_header Host \$host;
        # 直接覆盖客户端自带的值，后端限流依赖这里的真实 IP
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
NGINX
nginx -t
systemctl enable nginx
systemctl reload-or-restart nginx

echo "==> [4/4] 配置自动续期..."
cat > /etc/systemd/system/litao-cert-renew.service <<UNIT
[Unit]
Description=Renew Litao HTTPS certificate
After=network-online.target

[Service]
Type=oneshot
ExecStart=$CERTBOT_DIR/bin/certbot renew --quiet --cert-name litao
UNIT
cat > /etc/systemd/system/litao-cert-renew.timer <<'UNIT'
[Unit]
Description=Renew Litao HTTPS certificate every 6 hours

[Timer]
OnCalendar=*-*-* 00/6:00:00
RandomizedDelaySec=30m
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now litao-cert-renew.timer

curl -fsS --resolve "$IP:443:127.0.0.1" "https://$IP/api/health"
echo
echo "完成：https://$IP/home.html"
