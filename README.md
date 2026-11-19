# Rira Cafe

Order routing and management system for Rira Cafe: waiter/barista/kitchen/cashier/manager dashboards, online ordering, inventory, analytics, SMS and Telegram notifications, and automatic menu price sync to a Cloudflare Worker.

![Manager dashboard](static/manager.jpeg)

## Architecture

```
Browser / phone
      |
   nginx (TLS)
      |
  FastAPI  --  PostgreSQL        (orders, menu, staff, inventory, settings)
      |
  sync_prices.py --> Cloudflare Worker --> menu.riracafe.ir
```

- **Backend:** FastAPI + SQLAlchemy + PostgreSQL, served by uvicorn on `127.0.0.1:8000`.
- **Frontend:** server-rendered static HTML/CSS/JS in `static/`, no build step.
- **Public menu site:** Cloudflare Worker in `cafe-rira/`; menu data lives in `cafe-rira/menu-data.js`.
- **Price sync:** any menu change (`POST`/`PUT`/`PATCH`/`DELETE`) triggers `sync_prices.py` on the server, so prices publish even when the owner's PC is off.

## Features

- Role-based PIN login (waiter, barista, kitchen, cashier, manager, accountant)
- 13-tab manager dashboard: orders, menu, staff, stock, analytics, finance, SMS, settings and more
- Split bar/kitchen order flow with per-station status tracking
- Online ordering with masked-card capture and bilingual (FA/EN) customer messages
- Melipayamak SMS and Telegram staff notifications (never block the request path)
- Receipt generation, daily archive and low-stock tracking
- Automatic, category-preserving menu price sync to `menu.riracafe.ir`

## Quick start (Ubuntu 22.04 / 24.04)

One command installs everything: PostgreSQL, Python, nginx, the systemd service, optional HTTPS, and menu sync.

```bash
curl -fsSL https://raw.githubusercontent.com/TheBanith/rira-cafe/main/install.sh \
  | sudo bash -s -- --domain rira.leroi.lol
```

Optional flags: `--db-name`, `--db-user`, `--branch`, `--no-ssl`, `--dry-run`.
Environment variables `CLOUDFLARE_API_TOKEN`, `TG_BOT_TOKEN`, `SMS_USERNAME`, `SMS_PASSWORD` and `SMS_FROM` are written into the protected `.env` when set.

Preview what the installer would do without changing anything:

```bash
curl -fsSL https://raw.githubusercontent.com/TheBanith/rira-cafe/main/install.sh \
  | sudo bash -s -- --domain rira.leroi.lol --dry-run
```

### Update an existing install

```bash
sudo /opt/cafe-order-router/update.sh
```

The update script dumps the database to `/tmp/cafe_pre_update_*.dump` before pulling and restarting.

## Manual development setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # set DATABASE_URL at minimum
python seed.py            # optional demo menu/PINs, once only
python main.py            # http://127.0.0.1:8000
```

Open `http://127.0.0.1:8000/manager` and change every default PIN before exposing the app.

## Configuration

All settings are read from environment variables (`.env` in production). Copy `.env.example` to get started.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string (required) |
| `CLOUDFLARE_API_TOKEN` | Deploys the menu Worker from `sync_prices.py` |
| `CLOUDFLARE_ACCOUNT_ID` | Optional Cloudflare account identifier |
| `TG_BOT_TOKEN` / `NOTIF_BOT_TOKEN` | Telegram staff notification bot |
| `NOTIF_CHAT_*` | Telegram chat IDs per role |
| `SMS_USERNAME`, `SMS_PASSWORD`, `SMS_FROM` | Melipayamak SMS credentials |

Notification and SMS settings can also be saved from the manager dashboard; those values are stored in `site_settings` and take precedence over environment variables.

## Operations

```bash
systemctl status cafe
journalctl -u cafe -f
systemctl restart cafe
```

Database backup:

```bash
su - postgres -c 'pg_dump -Fc cafe_order_router > /tmp/cafe_backup.dump'
```

Rollback: restore the dump, check out the previous commit, then `systemctl restart cafe`.

The Worker source is in `cafe-rira/`. Deploy it manually with:

```bash
cd cafe-rira && npx wrangler deploy
```

## Repository layout

| Path | Contents |
| --- | --- |
| `main.py` | FastAPI application and all API routes |
| `database.py` | SQLAlchemy models and session handling |
| `sync_prices.py` | Publishes menu changes to the Worker |
| `static/` | Operator dashboards and customer pages |
| `cafe-rira/` | Cloudflare Worker menu site |
| `install.sh` | One-command production installer |
| `update.sh` | Pull, restart and back up an existing install |
| `.env.example` | Configuration template (no real secrets) |

## Version

`v1.0.0` — final production snapshot, committed as `7cc33fb`.
