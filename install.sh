#!/usr/bin/env bash
# Rira Cafe — one-command production installer (Ubuntu 22.04 / 24.04)
#
#   curl -fsSL https://raw.githubusercontent.com/TheBanith/rira-cafe/main/install.sh | sudo bash -s -- --domain rira.leroi.lol
#
# Dry run (prints actions, changes nothing):
#   curl -fsSL .../install.sh | sudo bash -s -- --domain example.com --dry-run
#
# All settings can also be passed as environment variables.
set -euo pipefail

DOMAIN="${DOMAIN:-}"
APP_DIR="${APP_DIR:-/opt/cafe-order-router}"
DB_NAME="${DB_NAME:-cafe_order_router}"
DB_USER="${DB_USER:-cafeadmin}"
DB_PASS="${DB_PASS:-}"
REPO="${REPO:-https://github.com/TheBanith/rira-cafe.git}"
BRANCH="${BRANCH:-main}"
WITH_SSL="${WITH_SSL:-1}"
DRY_RUN=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --domain) DOMAIN="${2:-}"; shift 2 ;;
    --dir) APP_DIR="${2:-}"; shift 2 ;;
    --db-name) DB_NAME="${2:-}"; shift 2 ;;
    --db-user) DB_USER="${2:-}"; shift 2 ;;
    --db-pass) DB_PASS="${2:-}"; shift 2 ;;
    --branch) BRANCH="${2:-}"; shift 2 ;;
    --no-ssl) WITH_SSL=0; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ -z "$DOMAIN" ]; then
  echo "ERROR: set a domain with --domain example.com (or DOMAIN=...)"
  exit 2
fi
if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: run as root (sudo bash ...)"
  exit 2
fi
if ! command -v apt-get >/dev/null 2>&1; then
  echo "ERROR: this installer supports Ubuntu/Debian (apt-get) only."
  exit 2
fi

run() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}
log() { printf '\n==> %s\n' "$*"; }

log "Installing system packages"
run apt-get update -y
run env DEBIAN_FRONTEND=noninteractive apt-get install -y \
  python3 python3-venv python3-dev build-essential curl git nginx \
  postgresql postgresql-client ca-certificates openssl

if [ -z "$DB_PASS" ]; then
  DB_PASS="$(openssl rand -hex 12)"
  log "Generated a database password (stored only in ${APP_DIR}/.env)"
fi

log "Creating PostgreSQL role and database (idempotent)"
run su - postgres -c "psql -tAc \"SELECT 1 FROM pg_roles WHERE rolname='${DB_USER}'\" | grep -q 1 || psql -c \\\"CREATE ROLE ${DB_USER} LOGIN PASSWORD '${DB_PASS}';\\\""
run su - postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'\" | grep -q 1 || createdb -O ${DB_USER} ${DB_NAME}"

log "Fetching application into ${APP_DIR}"
if [ -d "${APP_DIR}/.git" ]; then
  run git -C "$APP_DIR" fetch --all --quiet
  run git -C "$APP_DIR" reset --hard "origin/${BRANCH}"
else
  run mkdir -p "$APP_DIR"
  run git clone --branch "$BRANCH" --depth 1 "$REPO" "$APP_DIR"
fi

log "Creating Python virtual environment"
run python3 -m venv "${APP_DIR}/venv"
run "${APP_DIR}/venv/bin/pip" install --disable-pip-version-check --upgrade pip
run "${APP_DIR}/venv/bin/pip" install --disable-pip-version-check -r "${APP_DIR}/requirements.txt"

log "Writing protected configuration (${APP_DIR}/.env, mode 600)"
if [ "$DRY_RUN" -eq 0 ]; then
  umask 077
  {
    echo "DATABASE_URL=postgresql://${DB_USER}:${DB_PASS}@localhost:5432/${DB_NAME}"
    echo "CLOUDFLARE_API_TOKEN=${CLOUDFLARE_API_TOKEN:-}"
    echo "CLOUDFLARE_ACCOUNT_ID=${CLOUDFLARE_ACCOUNT_ID:-}"
    echo "TG_BOT_TOKEN=${TG_BOT_TOKEN:-}"
    echo "NOTIF_BOT_TOKEN=${NOTIF_BOT_TOKEN:-}"
    echo "SMS_USERNAME=${SMS_USERNAME:-}"
    echo "SMS_PASSWORD=${SMS_PASSWORD:-}"
    echo "SMS_FROM=${SMS_FROM:-}"
  } > "${APP_DIR}/.env"
  chmod 600 "${APP_DIR}/.env"
else
  echo "[dry-run] write ${APP_DIR}/.env with DATABASE_URL and optional tokens"
fi

log "Installing systemd service"
if [ "$DRY_RUN" -eq 0 ]; then
  cat > /etc/systemd/system/cafe.service <<EOF
[Unit]
Description=Rira Cafe order router
After=network.target postgresql.service

[Service]
Type=simple
WorkingDirectory=${APP_DIR}
EnvironmentFile=${APP_DIR}/.env
ExecStart=${APP_DIR}/venv/bin/python main.py
Restart=always
RestartSec=3
User=root

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable cafe
  systemctl restart cafe
else
  echo "[dry-run] write /etc/systemd/system/cafe.service and restart cafe"
fi

log "Installing nginx reverse proxy for ${DOMAIN}"
if [ "$DRY_RUN" -eq 0 ]; then
  cat > /etc/nginx/sites-available/cafe <<EOF
server {
    listen 80;
    server_name ${DOMAIN};

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
EOF
  ln -sfn /etc/nginx/sites-available/cafe /etc/nginx/sites-enabled/cafe
  nginx -t
  systemctl reload nginx
else
  echo "[dry-run] write nginx site, test config, reload nginx"
fi

if [ "$WITH_SSL" -eq 1 ] && [ "$DRY_RUN" -eq 0 ]; then
  log "Requesting Let's Encrypt certificate (only if domain resolves here)"
  if getent hosts "$DOMAIN" >/dev/null 2>&1; then
    if apt-cache policy certbot 2>/dev/null | grep -q 'Candidate: (none)'; then
      echo "certbot package unavailable; install certbot separately and run: certbot --nginx -d ${DOMAIN}"
    else
      run env DEBIAN_FRONTEND=noninteractive apt-get install -y certbot python3-certbot-nginx
      run certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email --redirect || \
        echo "Certbot did not complete (DNS/firewall?). Re-run: certbot --nginx -d ${DOMAIN}"
    fi
  else
    echo "Domain does not resolve to this host yet; skipped TLS. Re-run certbot later."
  fi
elif [ "$WITH_SSL" -eq 1 ]; then
  echo "[dry-run] request certificate for ${DOMAIN} if it resolves"
fi

if [ -n "${CLOUDFLARE_API_TOKEN:-}" ]; then
  log "Installing Node 20 and wrangler for menu price sync"
  if [ "$DRY_RUN" -eq 0 ]; then
    if ! command -v node >/dev/null 2>&1 || ! node -v 2>/dev/null | grep -q '^v20'; then
      curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
      apt-get install -y nodejs
    fi
    npm install -g wrangler@4.86.0
    (cd "${APP_DIR}/cafe-rira" && wrangler deploy || echo "Worker deploy failed; check CLOUDFLARE_API_TOKEN and wrangler.toml")
  else
    echo "[dry-run] install node/wrangler and deploy menu Worker"
  fi
fi

log "Health check"
if [ "$DRY_RUN" -eq 0 ]; then
  sleep 3
  systemctl is-active --quiet cafe && echo "cafe.service: active" || { echo "cafe.service: FAILED (journalctl -u cafe -n 50)"; exit 1; }
  curl -fsS -o /dev/null -w "http://127.0.0.1:8000/ -> %{http_code}\n" http://127.0.0.1:8000/
else
  echo "[dry-run] check cafe.service and http://127.0.0.1:8000/"
fi

log "Done"
echo "App:      ${APP_DIR}"
echo "Config:   ${APP_DIR}/.env (chmod 600 — back it up securely)"
echo "Domain:   https://${DOMAIN}"
echo "Logs:     journalctl -u cafe -f"
echo "Update:   sudo ${APP_DIR}/update.sh"
