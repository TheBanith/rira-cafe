#!/usr/bin/env bash
# Pull the latest release and restart Rira Cafe. Safe to re-run.
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/cafe-order-router}"
BRANCH="${BRANCH:-main}"
DRY_RUN="${DRY_RUN:-0}"

run() { if [ "$DRY_RUN" = 1 ]; then echo "[dry-run] $*"; else "$@"; fi; }

echo "==> Backing up database before update"
BACKUP="/tmp/cafe_pre_update_$(date +%Y%m%d_%H%M%S).dump"
if [ "$DRY_RUN" = 0 ]; then
  su - postgres -c "pg_dump -Fc ${DB_NAME:-cafe_order_router} > ${BACKUP}"
  echo "Backup: ${BACKUP}"
else
  echo "[dry-run] pg_dump -> ${BACKUP}"
fi

echo "==> Pulling ${BRANCH}"
run git -C "$APP_DIR" fetch --all --quiet
run git -C "$APP_DIR" reset --hard "origin/${BRANCH}"

echo "==> Updating dependencies"
run "${APP_DIR}/venv/bin/pip" install --disable-pip-version-check -r "${APP_DIR}/requirements.txt"

echo "==> Restarting service"
run systemctl restart cafe
run systemctl is-active cafe

echo "==> Health check"
run curl -fsS -o /dev/null -w 'http://127.0.0.1:8000/ -> %{http_code}\n' http://127.0.0.1:8000/
echo "Done. Rollback DB from ${BACKUP} if needed."
