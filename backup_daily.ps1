# Cafe Order Router - Daily Backup Script
# Runs via Windows Task Scheduler

$ErrorActionPreference = "SilentlyContinue"
$VPS_HOST = "95.182.96.250"
$VPS_USER = "root"
$VPS_PASS = "GxafJBAErUR0"
$VPS_HOSTKEY = "SHA256:KH7VvtZDLyZjYnh7tNeFHuD1bHfH/6gXsoPFuIOnE1E"
$BACKUP_DIR = "C:\Users\The Bandit\cafe-order-router\backups"
$PLINK = "C:\Program Files (x86)\PuTTY\plink.exe"
$PSCP = "C:\Program Files (x86)\PuTTY\pscp.exe"

$DATE = Get-Date -Format "yyyyMMdd"
$BACKUP_FILE = "cafe_backup_$DATE.dump"
$EXPORT_FILE = "cafe_export_$DATE.json"
$LOG_FILE = "$BACKUP_DIR\backup_log.txt"

function Log($msg) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "$ts - $msg" | Out-File -FilePath $LOG_FILE -Append
}

Log "Starting daily backup..."

# Create backup on VPS
Log "Creating database dump on VPS..."
$backupCmd = "su - postgres -c 'pg_dump -Fc cafe_order_router > /tmp/${BACKUP_FILE}'"
& $PLINK -batch -hostkey $VPS_HOSTKEY -pw $VPS_PASS "${VPS_USER}@${VPS_HOST}" $backupCmd 2>&1 | Out-Null

# Create JSON export on VPS
Log "Creating JSON export on VPS..."
& $PLINK -batch -hostkey $VPS_HOSTKEY -pw $VPS_PASS "${VPS_USER}@${VPS_HOST}" @"
cat > /tmp/daily_export.py << 'PYEOF'
import json, psycopg2
from datetime import datetime, timedelta, time

conn = psycopg2.connect('postgresql://cafeadmin:cafe2024secure@localhost:5432/cafe_order_router')
cur = conn.cursor()

today = datetime.utcnow().date()
today_start = datetime.combine(today, time(0, 0, 0))
today_end = datetime.combine(today, time(23, 59, 59))

cur.execute('SELECT * FROM closed_orders WHERE closed_at >= %s AND closed_at <= %s', (today_start, today_end))
cols = [d[0] for d in cur.description]
today_orders = [dict(zip(cols, row)) for row in cur.fetchall()]

cur.execute('SELECT * FROM closed_orders ORDER BY closed_at DESC LIMIT 100')
cols = [d[0] for d in cur.description]
recent_archive = [dict(zip(cols, row)) for row in cur.fetchall()]

cur.execute('SELECT * FROM menu_items WHERE is_active = true')
cols = [d[0] for d in cur.description]
menu = [dict(zip(cols, row)) for row in cur.fetchall()]

cur.execute('SELECT * FROM inventory_items WHERE is_active = true')
cols = [d[0] for d in cur.description]
inventory = [dict(zip(cols, row)) for row in cur.fetchall()]

export = {
    'backup_date': datetime.utcnow().isoformat(),
    'today': today.isoformat(),
    'today_summary': {'total_orders': len(today_orders), 'total_revenue': sum(o['total_price'] for o in today_orders)},
    'today_orders': today_orders,
    'recent_archive': recent_archive,
    'menu_items': menu,
    'inventory': inventory,
}

with open('/tmp/$EXPORT_FILE', 'w') as f:
    json.dump(export, f, indent=2, default=str)

print(f'OK: {len(today_orders)} orders today, {len(menu)} menu, {len(inventory)} inventory')
conn.close()
PYEOF
/opt/cafe-order-router/venv/bin/python3 /tmp/daily_export.py
"@ 2>&1 | Out-Null

# Download files from VPS
Log "Downloading backup dump..."
$remotePath = "${VPS_USER}@${VPS_HOST}:/tmp/${BACKUP_FILE}"
& $PSCP -batch -hostkey $VPS_HOSTKEY -pw $VPS_PASS $remotePath "$BACKUP_DIR\$BACKUP_FILE" 2>&1 | Out-Null

Log "Downloading JSON export..."
$remotePath2 = "${VPS_USER}@${VPS_HOST}:/tmp/${EXPORT_FILE}"
& $PSCP -batch -hostkey $VPS_HOSTKEY -pw $VPS_PASS $remotePath2 "$BACKUP_DIR\$EXPORT_FILE" 2>&1 | Out-Null

# Clean up VPS temp files
$cleanupCmd = "rm -f /tmp/${BACKUP_FILE} /tmp/${EXPORT_FILE} /tmp/daily_export.py"
& $PLINK -batch -hostkey $VPS_HOSTKEY -pw $VPS_PASS "${VPS_USER}@${VPS_HOST}" $cleanupCmd 2>&1 | Out-Null

# Delete backups older than 30 days
Log "Cleaning old backups (keeping 30 days)..."
Get-ChildItem "$BACKUP_DIR\cafe_backup_*.dump" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } | Remove-Item -Force
Get-ChildItem "$BACKUP_DIR\cafe_export_*.json" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } | Remove-Item -Force

# Verify files exist
$dumpExists = Test-Path "$BACKUP_DIR\$BACKUP_FILE"
$jsonExists = Test-Path "$BACKUP_DIR\$EXPORT_FILE"

if ($dumpExists -and $jsonExists) {
    $dumpSize = (Get-Item "$BACKUP_DIR\$BACKUP_FILE").Length
    $jsonSize = (Get-Item "$BACKUP_DIR\$EXPORT_FILE").Length
    Log "SUCCESS: Dump ($dumpSize bytes), JSON ($jsonSize bytes)"
} else {
    Log "ERROR: Missing files - dump=$dumpExists, json=$jsonExists"
}

Log "Backup complete."
