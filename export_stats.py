import json
import os
import psycopg2
from datetime import datetime, timedelta, time

conn = psycopg2.connect(os.environ.get('DATABASE_URL', 'postgresql://localhost/cafe_order_router'))
cur = conn.cursor()

yesterday = datetime.utcnow().date() - timedelta(days=1)
yesterday_start = datetime.combine(yesterday, time(0, 0, 0))
yesterday_end = datetime.combine(yesterday, time(23, 59, 59))

# Yesterday's closed orders
cur.execute('SELECT * FROM closed_orders WHERE closed_at >= %s AND closed_at <= %s', (yesterday_start, yesterday_end))
cols = [d[0] for d in cur.description]
closed_orders = [dict(zip(cols, row)) for row in cur.fetchall()]

# All archive
cur.execute('SELECT * FROM closed_orders ORDER BY closed_at DESC')
cols = [d[0] for d in cur.description]
all_archive = [dict(zip(cols, row)) for row in cur.fetchall()]

# All menu items
cur.execute('SELECT * FROM menu_items WHERE is_active = true ORDER BY category, subcategory, name')
cols = [d[0] for d in cur.description]
menu = [dict(zip(cols, row)) for row in cur.fetchall()]

# All inventory
cur.execute('SELECT * FROM inventory_items WHERE is_active = true ORDER BY category, name')
cols = [d[0] for d in cur.description]
inventory = [dict(zip(cols, row)) for row in cur.fetchall()]

export = {
    'export_date': datetime.utcnow().isoformat(),
    'yesterday_date': yesterday.isoformat(),
    'yesterday_summary': {
        'total_orders': len(closed_orders),
        'total_revenue': sum(o['total_price'] for o in closed_orders),
    },
    'yesterday_orders': closed_orders,
    'all_archive': all_archive,
    'menu_items': menu,
    'inventory': inventory,
}

with open('/tmp/cafe_full_export.json', 'w') as f:
    json.dump(export, f, indent=2, default=str)

print(f'Exported: {len(closed_orders)} orders from {yesterday}, {len(all_archive)} total archive, {len(menu)} menu items, {len(inventory)} inventory items')
conn.close()
