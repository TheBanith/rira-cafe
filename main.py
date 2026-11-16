import os
import json
import asyncio
import secrets
import subprocess
from datetime import datetime, timedelta
from typing import Optional
from fastapi import FastAPI, Depends, Query, HTTPException, Request, Response, UploadFile, File, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from database import init_db, get_db, engine, SessionLocal, SiteSettings, MenuItem, Order, OrderItem, ClosedOrder, RolePin, InventoryItem, Staff

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

# --- Session Management ---
sessions = {}  # token -> {"role": str, "created": datetime}

def create_session(role: str) -> str:
    token = secrets.token_hex(16)
    sessions[token] = {"role": role, "created": datetime.utcnow()}
    return token

def validate_session(token: str) -> Optional[str]:
    if not token or token not in sessions:
        return None
    session = sessions[token]
    # Session expires after 12 hours
    if (datetime.utcnow() - session["created"]).total_seconds() > 43200:
        del sessions[token]
        return None
    return session["role"]

def launch_price_sync():
    """Update the static menu after a manager price change without delaying the API response."""
    try:
        subprocess.Popen(
            ['/opt/cafe-order-router/venv/bin/python', '/opt/cafe-order-router/sync_prices.py'],
            cwd='/opt/cafe-order-router/cafe-rira',
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def require_auth(allowed_roles: list = None):
    """Dependency that requires a valid session"""
    def check(request: Request):
        token = request.cookies.get("session_token")
        role = validate_session(token)
        if not role:
            raise HTTPException(status_code=307, headers={"Location": "/"})
        if allowed_roles and role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Access denied")
        return role
    return check

# --- Notification Center (Telegram fan-out) ---
import urllib.request, urllib.parse  # ponytail: no extra dep; sync send is fine on order create (small fan-out)
NOTIF_BOT_TOKEN = os.environ.get("NOTIF_BOT_TOKEN", "")  # default: roll up to TG_BOT_TOKEN below
NOTIF_CHAT_BARISTA = os.environ.get("NOTIF_CHAT_BARISTA", "")
NOTIF_CHAT_KITCHEN = os.environ.get("NOTIF_CHAT_KITCHEN", "")
NOTIF_CHAT_WAITER = os.environ.get("NOTIF_CHAT_WAITER", "")
NOTIF_CHAT_CASHIER = os.environ.get("NOTIF_CHAT_CASHIER", "")
NOTIF_CHAT_MANAGER = os.environ.get("NOTIF_CHAT_MANAGER", "")

def _notif_token() -> str:
    t = NOTIF_BOT_TOKEN or os.environ.get("TG_BOT_TOKEN", "") or os.environ.get("BOT_TOKEN", "")
    if t:
        return t
    db = SessionLocal()
    try:
        row = db.query(SiteSettings).filter(SiteSettings.key == "NOTIF_BOT_TOKEN").first()
        return row.value if row and row.value else ""
    finally:
        db.close()

def _notif_chat(role_key: str) -> str:
    env_map = {
        "barista": NOTIF_CHAT_BARISTA, "kitchen": NOTIF_CHAT_KITCHEN,
        "waiter": NOTIF_CHAT_WAITER, "cashier": NOTIF_CHAT_CASHIER,
        "manager": NOTIF_CHAT_MANAGER,
    }
    if env_map.get(role_key):
        return env_map[role_key]
    db = SessionLocal()
    try:
        db_key = {"barista": "NOTIF_CHAT_BARISTA", "kitchen": "NOTIF_CHAT_KITCHEN", "waiter": "NOTIF_CHAT_WAITER", "cashier": "NOTIF_CHAT_CASHIER", "manager": "NOTIF_CHAT_MANAGER"}[role_key]
        row = db.query(SiteSettings).filter(SiteSettings.key == db_key).first()
        return row.value if row and row.value else ""
    finally:
        db.close()

def _split_chats(raw: str):
    # accept multiple chat ids separated by comma / space / newline
    import re
    return [x for x in re.split(r"[\s,]+", (raw or "").strip()) if x]

def _tg_send(token: str, chat_id: str, text: str, reply_markup: dict = None):
    if not token or not chat_id:
        return None
    try:
        payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if reply_markup:
            payload["reply_markup"] = json.dumps(reply_markup)
        data = urllib.parse.urlencode(payload).encode()
        with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data, method="POST"), timeout=8) as resp:
            body = json.loads(resp.read().decode())
            mid = (body.get("result") or {}).get("message_id")
            return int(mid) if mid else None
    except Exception:
        return None  # ponytail: notification is best-effort; order must not fail

def _tg_delete(token: str, chat_id: str, msg_id: int):
    if not token or not chat_id or not msg_id:
        return
    try:
        payload = {"chat_id": chat_id, "message_id": str(msg_id)}
        data = urllib.parse.urlencode(payload).encode()
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/deleteMessage", data=data, method="POST"), timeout=8)
    except Exception:
        pass

def _tg_store_msg(order_id: int, side: str, chat_id: str, msg_id: int):
    if not msg_id or not chat_id:
        return
    try:
        db = SessionLocal()
        try:
            key = f"tg_msg:{order_id}:{side}:{chat_id}"
            row = db.query(SiteSettings).filter(SiteSettings.key == key).first()
            if row: row.value = str(msg_id)
            else: db.add(SiteSettings(key=key, value=str(msg_id)))
            db.commit()
        finally: db.close()
    except Exception:
        pass

def _tg_delete_order_msgs(order_id: int):
    tok = _notif_token()
    if not tok:
        return
    try:
        db = SessionLocal()
        try:
            rows = db.query(SiteSettings).filter(SiteSettings.key.like(f"tg_msg:{order_id}:%")).all()
            for r in rows:
                # key = tg_msg:{order_id}:{side}:{chat_id}
                parts = r.key.split(":")
                chat_id = parts[3] if len(parts) >= 4 else ""
                try: mid = int(r.value)
                except: mid = 0
                if chat_id and mid:
                    _tg_delete(tok, chat_id, mid)
                db.delete(r)
            if rows:
                db.commit()
        finally: db.close()
    except Exception:
        pass

def _tg_edit(token: str, chat_id: str, msg_id: int, text: str, reply_markup: dict = None):
    if not token or not chat_id or not msg_id:
        return
    try:
        payload = {"chat_id": chat_id, "message_id": msg_id, "text": text, "parse_mode": "HTML"}
        if reply_markup is not None:
            payload["reply_markup"] = json.dumps(reply_markup)
        data = urllib.parse.urlencode(payload).encode()
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/editMessageText", data=data, method="POST"), timeout=8)
    except Exception:
        pass

def _order_kb(order_id: int, status: str) -> dict:
    if status == "pending":
        return {"inline_keyboard": [[{"text": "▶️ Start", "callback_data": f"start:{order_id}"}, {"text": "✅ Done", "callback_data": f"done:{order_id}"}]]}
    if status == "in_progress":
        return {"inline_keyboard": [[{"text": "✅ Done", "callback_data": f"done:{order_id}"}]]}
    return None  # ready/paid -> remove buttons

def _order_kb_split(order_id: int, side: str, side_status: str) -> dict:
    # side-specific buttons: bar_* / kit_*
    if side_status == "pending":
        return {"inline_keyboard": [[{"text": "▶️ Start", "callback_data": f"bar_start:{order_id}" if side == "bar" else f"kit_start:{order_id}"}, {"text": "✅ Done", "callback_data": f"bar_done:{order_id}" if side == "bar" else f"kit_done:{order_id}"}]]}
    if side_status == "in_progress":
        return {"inline_keyboard": [[{"text": "✅ Done", "callback_data": f"bar_done:{order_id}" if side == "bar" else f"kit_done:{order_id}"}]]}
    return None

def _split_overall(bar_s, kit_s):
    vals = [v for v in [bar_s, kit_s] if v]
    if not vals:
        return "pending"
    if any(v == "pending" for v in vals):
        return "in_progress" if any(v == "in_progress" for v in vals) else "pending"
    if all(v == "ready" for v in vals):
        return "ready"
    if any(v == "in_progress" for v in vals):
        return "in_progress"
    return vals[0]

def _order_text(order_id: int, table: str, items, status: str) -> str:
    icon = {"pending": "🆕", "in_progress": "⏳", "ready": "✅", "paid": "💰"}.get(status, "•")
    tag = {"pending": "NEW", "in_progress": "IN PROGRESS", "ready": "READY", "paid": "CLOSED"}.get(status, status)
    lines = "\n".join(f"• {n} ×{q}" for n, q in items)
    return f"{icon} <b>Order #{order_id}</b> — Table {table}  [{tag}]\n\n{lines}"

def _order_text_split(order_id: int, table: str, items, side_status: str) -> str:
    return _order_text(order_id, table, items, side_status)

def notify_new_order(table: str, order_id: int, items_by_cat: dict):
    tok = _notif_token()
    if not tok:
        return
    cb, ck, cw, cc = _notif_chat("barista"), _notif_chat("kitchen"), _notif_chat("waiter"), _notif_chat("cashier")
    cm = _notif_chat("manager")
    # split-order: bar gets bar buttons, kitchen gets kit buttons; mixed order = 2 independent sides
    db2 = SessionLocal()
    try:
        o = db2.query(Order).get(order_id)
        bs = (o.bar_status or "pending") if o else "pending"
        ks = (o.kitchen_status or "pending") if o else "pending"
    except Exception:
        bs = ks = "pending"
    finally:
        try: db2.close()
        except: pass
    if items_by_cat.get("drink") and cb:
        mid = _tg_send(tok, cb, _order_text_split(order_id, table, items_by_cat["drink"], bs), _order_kb_split(order_id, "bar", bs))
        _tg_store_msg(order_id, "bar", cb, mid)
    if items_by_cat.get("food") and ck:
        mid = _tg_send(tok, ck, _order_text_split(order_id, table, items_by_cat["food"], ks), _order_kb_split(order_id, "kitchen", ks))
        _tg_store_msg(order_id, "kitchen", ck, mid)
    all_items = (items_by_cat.get("drink") or []) + (items_by_cat.get("food") or [])
    kb_all = _order_kb(order_id, "pending")
    if all_items and cw:
        mid = _tg_send(tok, cw, _order_text(order_id, table, all_items, "pending"), kb_all)
        _tg_store_msg(order_id, "all_waiter", cw, mid)
    if all_items and cc:
        mid = _tg_send(tok, cc, _order_text(order_id, table, all_items, "pending"), kb_all)
        _tg_store_msg(order_id, "all_cashier", cc, mid)
    # manager gets EVERYTHING in one message (cm may be several comma/space separated ids)
    if all_items and cm:
        for idx, one in enumerate(_split_chats(cm)):
            mid = _tg_send(tok, one, _order_text(order_id, table, all_items, "pending"), kb_all)
            _tg_store_msg(order_id, f"all_manager{idx}", one, mid)

# --- SSE ---
sse_queues: list[asyncio.Queue] = []


async def broadcast(event: str, data: dict):
    msg = f"event: {event}\ndata: {json.dumps(data)}\n\n"
    for q in sse_queues:
        await q.put(msg)


# --- Pydantic models ---
class OrderItemIn(BaseModel):
    menu_item_id: int
    quantity: int = 1


class OrderCreate(BaseModel):
    table_number: str
    notes: str = ""
    items: list[OrderItemIn]
    customer_phone: str = ""


class StatusUpdate(BaseModel):
    status: str

class TableUpdate(BaseModel):
    table_number: str

class CloseOrder(BaseModel):
    closed_by: str = "cashier"


class PinVerify(BaseModel):
    role: str
    pin: str


class PriceUpdate(BaseModel):
    price: float


class OrderUpdate(BaseModel):
    items: list[OrderItemIn]
    notes: str = ""


class PaymentSubmit(BaseModel):
    card_number: str
    card_holder: str = ""
    payment_proof: str  # base64 image


class PaymentConfirm(BaseModel):
    confirmed: bool


class InventoryCreate(BaseModel):
    name: str
    category: str
    unit: str = "pcs"
    quantity: float = 0
    min_quantity: float = 0
    cost_per_unit: float = 0


class InventoryUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    unit: Optional[str] = None
    quantity: Optional[float] = None
    min_quantity: Optional[float] = None
    cost_per_unit: Optional[float] = None


class StaffCreate(BaseModel):
    name: str
    role: str
    pin: str

class StaffUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    pin: Optional[str] = None
    is_active: Optional[bool] = None


# --- Startup ---
@app.on_event("startup")
def startup():
    init_db()
    # Migration: add card_number/card_holder columns if missing
    from sqlalchemy import text
    with engine.connect() as conn:
        for col in ["card_number", "card_holder", "bar_status", "kitchen_status", "customer_phone"]:
            try:
                conn.execute(text(f"ALTER TABLE orders ADD COLUMN {col} TEXT DEFAULT ''"))
                conn.commit()
            except Exception:
                pass  # column already exists
        try:
            conn.execute(text("ALTER TABLE closed_orders ADD COLUMN closed_by_staff_id INTEGER"))
            conn.commit()
        except Exception:
            pass
    # Seed default merchant card settings
    db = SessionLocal()
    defaults = {
        "merchant_card": "6219-8610-3456-7890",
        "merchant_name": "کافه ریرا",
    }
    for k, v in defaults.items():
        if not db.query(SiteSettings).filter(SiteSettings.key == k).first():
            db.add(SiteSettings(key=k, value=v))
    db.commit()
    db.close()


# --- Pages ---
@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/menu")
def customer_menu():
    return FileResponse("static/menu.html")


@app.get("/menu/{table}")
def customer_menu_table(table: str):
    return FileResponse("static/menu.html")


@app.get("/online")
def online_ordering():
    return FileResponse("static/online.html")


@app.get("/waiter")
def waiter_page(role: str = Depends(require_auth(["waiter", "manager"]))):
    return FileResponse("static/waiter.html")


@app.get("/barista")
def barista_page(role: str = Depends(require_auth(["barista", "manager"]))):
    return FileResponse("static/barista.html")


@app.get("/kitchen")
def kitchen_page(role: str = Depends(require_auth(["kitchen", "manager"]))):
    return FileResponse("static/kitchen.html")


@app.get("/cashier")
def cashier_page(role: str = Depends(require_auth(["cashier", "manager"]))):
    return FileResponse("static/cashier.html")


@app.get("/manager")
def manager_page(role: str = Depends(require_auth(["manager"]))):
    return FileResponse("static/manager.html")


@app.get("/inventory")
def inventory_page(role: str = Depends(require_auth(["manager"]))):
    return FileResponse("static/inventory.html")


@app.get("/accountant")
def accountant_page(role: str = Depends(require_auth(["accountant", "manager"]))):
    return FileResponse("static/accountant.html")


# --- PIN Verification ---
@app.post("/api/verify-pin")
def verify_pin(body: PinVerify, response: Response, db: Session = Depends(get_db)):
    # Try Staff table first (individual accounts), fall back to RolePin
    staff = db.query(Staff).filter(Staff.pin == body.pin, Staff.is_active == True).first()
    if staff and staff.role == body.role:
        token = create_session(body.role)
        response.set_cookie(
            key="session_token",
            value=token,
            httponly=True,
            max_age=43200,  # 12 hours
            samesite="lax"
        )
        return {"ok": True, "role": body.role, "staff_id": staff.id, "staff_name": staff.name}
    role_pin = db.query(RolePin).filter(RolePin.role == body.role).first()
    if not role_pin:
        raise HTTPException(404, "Role not found")
    if role_pin.pin != body.pin:
        raise HTTPException(401, "Invalid PIN")
    # Create session and set cookie
    token = create_session(body.role)
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        max_age=43200,  # 12 hours
        samesite="lax"
    )
    return {"ok": True, "role": body.role}


@app.post("/api/logout")
def logout(response: Response, request: Request):
    token = request.cookies.get("session_token")
    if token and token in sessions:
        del sessions[token]
    response.delete_cookie("session_token")
    return {"ok": True}


# --- Staff Center (manager-only) ---
ALLOWED_STAFF_ROLES = ["waiter", "barista", "kitchen", "cashier", "manager"]

@app.get("/api/staff")
def list_staff(role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    rows = db.query(Staff).order_by(Staff.is_active.desc(), Staff.role, Staff.name).all()
    return [{"id": s.id, "name": s.name, "role": s.role, "pin": s.pin, "is_active": s.is_active, "created_at": s.created_at.isoformat() if s.created_at else ""} for s in rows]

@app.post("/api/staff")
def create_staff(body: StaffCreate, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    if body.role not in ALLOWED_STAFF_ROLES:
        raise HTTPException(400, "Invalid role")
    if db.query(Staff).filter(Staff.pin == body.pin).first():
        raise HTTPException(400, "PIN already in use")
    if db.query(RolePin).filter(RolePin.pin == body.pin).first():
        raise HTTPException(400, "PIN already in use (system)")
    s = Staff(name=body.name.strip(), role=body.role, pin=body.pin.strip())
    db.add(s); db.commit(); db.refresh(s)
    return {"ok": True, "id": s.id}

@app.patch("/api/staff/{staff_id}")
def update_staff(staff_id: int, body: StaffUpdate, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    s = db.query(Staff).get(staff_id)
    if not s:
        raise HTTPException(404, "Staff not found")
    if body.pin is not None and body.pin.strip() != s.pin:
        if db.query(Staff).filter(Staff.pin == body.pin.strip(), Staff.id != staff_id).first():
            raise HTTPException(400, "PIN already in use")
        if db.query(RolePin).filter(RolePin.pin == body.pin.strip()).first():
            raise HTTPException(400, "PIN already in use (system)")
        s.pin = body.pin.strip()
    if body.name is not None:
        s.name = body.name.strip()
    if body.role is not None:
        if body.role not in ALLOWED_STAFF_ROLES:
            raise HTTPException(400, "Invalid role")
        s.role = body.role
    if body.is_active is not None:
        s.is_active = body.is_active
    db.commit()
    return {"ok": True}

@app.delete("/api/staff/{staff_id}")
def delete_staff(staff_id: int, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    s = db.query(Staff).get(staff_id)
    if not s:
        raise HTTPException(404, "Staff not found")
    s.is_active = False
    db.commit()
    return {"ok": True}

NOTIF_ALLOW = ["NOTIF_BOT_TOKEN", "NOTIF_CHAT_BARISTA", "NOTIF_CHAT_KITCHEN", "NOTIF_CHAT_WAITER", "NOTIF_CHAT_CASHIER", "NOTIF_CHAT_MANAGER"]

@app.get("/api/notif/config")
def notif_config(role: str = Depends(require_auth(["manager"]))):
    # Read from env first, then SiteSettings fallback (so manager can save without redeploy)
    out = {}
    db = SessionLocal()
    try:
        for k in NOTIF_ALLOW:
            v = os.environ.get(k, "")
            row = db.query(SiteSettings).filter(SiteSettings.key == k).first()
            if row and row.value:
                v = row.value
            out[k] = v
    finally:
        db.close()
    return out

@app.put("/api/notif/config")
async def notif_config_save(request: Request, role: str = Depends(require_auth(["manager"]))):
    body = await request.json()
    db = SessionLocal()
    try:
        for k in NOTIF_ALLOW:
            if k in body:
                row = db.query(SiteSettings).filter(SiteSettings.key == k).first()
                if row:
                    row.value = str(body[k] or "")
                else:
                    db.add(SiteSettings(key=k, value=str(body[k] or "")))
        db.commit()
    finally:
        db.close()
    return {"ok": True}

@app.post("/api/notif/test")
async def notif_test(request: Request, role: str = Depends(require_auth(["manager"]))):
    body = await request.json() if request.headers.get("content-type","").startswith("application/json") else {}
    which = (body.get("which") or "barista").lower()
    tok = _notif_token()
    # Allow ad-hoc token/chat from body for first-time testing without save
    tok = (body.get("bot_token") or "").strip() or tok
    chat_map = {
        "barista": (body.get("chat_id") or NOTIF_CHAT_BARISTA),
        "kitchen": (body.get("chat_id") or NOTIF_CHAT_KITCHEN),
        "waiter": (body.get("chat_id") or NOTIF_CHAT_WAITER),
        "cashier": (body.get("chat_id") or NOTIF_CHAT_CASHIER),
        "manager": (body.get("chat_id") or NOTIF_CHAT_MANAGER),
    }
    # if chat_id supplied in body, it wins; otherwise use saved
    if not chat_map[which]:
        db2 = SessionLocal()
        try:
            k = {"barista":"NOTIF_CHAT_BARISTA","kitchen":"NOTIF_CHAT_KITCHEN","waiter":"NOTIF_CHAT_WAITER","cashier":"NOTIF_CHAT_CASHIER","manager":"NOTIF_CHAT_MANAGER"}[which]
            row = db2.query(SiteSettings).filter(SiteSettings.key == k).first()
            if row and row.value:
                chat_map[which] = row.value
        finally:
            db2.close()
    chat = (body.get("chat_id") or chat_map.get(which) or "").strip()
    if not tok:
        raise HTTPException(400, "No bot token (set NOTIF_BOT_TOKEN)")
    if not chat:
        raise HTTPException(400, f"No chat_id for {which}")
    _tg_send(tok, chat, f"🔔 <b>Test ping — {which}</b>\nNotification Center is wired. New orders with this category will go here.")
    return {"ok": True}

@app.get("/api/sms/config")
def sms_config(role: str = Depends(require_auth(["manager"]))):
    out = {}
    db = SessionLocal()
    try:
        for k in SMS_ALLOW:
            v = os.environ.get(k, "")
            row = db.query(SiteSettings).filter(SiteSettings.key == k).first()
            if row and row.value:
                v = row.value
            out[k] = v
    finally:
        db.close()
    return out

@app.put("/api/sms/config")
async def sms_config_save(request: Request, role: str = Depends(require_auth(["manager"]))):
    body = await request.json()
    db = SessionLocal()
    try:
        for k in SMS_ALLOW:
            if k in body:
                row = db.query(SiteSettings).filter(SiteSettings.key == k).first()
                if row:
                    row.value = str(body[k] or "")
                else:
                    db.add(SiteSettings(key=k, value=str(body[k] or "")))
        db.commit()
    finally:
        db.close()
    return {"ok": True}

@app.post("/api/sms/test")
async def sms_test(request: Request, role: str = Depends(require_auth(["manager"]))):
    body = await request.json() if request.headers.get("content-type","").startswith("application/json") else {}
    to = _normalize_mobile(body.get("to") or _sms_setting("SMS_STAFF_PHONE"))
    if not to:
        raise HTTPException(400, "Provide a valid mobile (09xxxxxxxxx)")
    ok = _sms_send(to, _sms_receipt_text(123, 45000))
    if not ok:
        raise HTTPException(400, "SMS failed — check key/sender/credit")
    return {"ok": True}

# --- SMS (Melipayamak console — dedicated line, free text) ---
SMS_ALLOW = ["SMS_ENABLED", "SMS_KEY", "SMS_FROM", "SMS_STAFF_PHONE", "SMS_STAFF_ENABLED"]

def _sms_setting(key: str, default: str = "") -> str:
    v = os.environ.get(key, "")
    if v:
        return v
    db = SessionLocal()
    try:
        row = db.query(SiteSettings).filter(SiteSettings.key == key).first()
        return row.value if row and row.value else default
    finally:
        db.close()

def _fa_digits(s) -> str:
    return str(s).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

def _fa_amount(n) -> str:
    # 1250 -> "۱,۲۵۰" (comma grouping, Persian digits)
    try:
        grouped = "{:,}".format(int(round(float(n))))
    except Exception:
        grouped = str(n)
    return _fa_digits(grouped)

def _normalize_mobile(raw: str) -> str:
    # accept 09xxxxxxxxx / +989xxxxxxxxx / 989xxxxxxxxx / 9xxxxxxxxx -> 09xxxxxxxxx, else ""
    import re
    d = re.sub(r"\D", "", raw or "")
    if d.startswith("0098"): d = d[4:]
    if d.startswith("98") and len(d) == 12: d = d[2:]
    if len(d) == 10 and d.startswith("9"): d = "0" + d
    return d if (len(d) == 11 and d.startswith("09")) else ""

def _sms_send(to: str, text: str) -> bool:
    key = _sms_setting("SMS_KEY")
    frm = _sms_setting("SMS_FROM")
    to = _normalize_mobile(to)
    if not key or not frm or not to:
        return False
    try:
        data = json.dumps({"from": frm, "to": to, "text": text}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"https://console.melipayamak.com/api/send/simple/{key}",
            data=data, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            body = json.loads(r.read().decode())
            return bool(body.get("recId"))
    except Exception:
        return False  # ponytail: best-effort; never block the order flow

def _sms_receipt_text(order_id: int, total) -> str:
    return (
        "☕ کافه ری‌را\n"
        "━━━━━━━━━━━\n"
        f"✅ سفارش #{_fa_digits(order_id)} ثبت و تایید شد\n"
        f"🧾 مبلغ: {_fa_amount(total)} ت\n"
        "🌹 از انتخاب شما سپاسگزاریم\n"
        "لغو11"
    )

def _sms_receipt_once(order_id: int, phone: str, total) -> bool:
    # send receipt exactly once per order (dedup via site_settings marker)
    if _sms_setting("SMS_ENABLED") != "1" or not _normalize_mobile(phone or ""):
        return False
    db = SessionLocal()
    try:
        mk = f"sms_sent:{order_id}"
        if db.query(SiteSettings).filter(SiteSettings.key == mk).first():
            return False  # already sent
        db.add(SiteSettings(key=mk, value="1")); db.commit()
    finally:
        db.close()
    return _sms_send(phone, _sms_receipt_text(order_id, total))

def _tg_answer(token: str, callback_id: str, text: str = ""):
    try:
        payload = {"callback_query_id": callback_id}
        if text:
            payload["text"] = text
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/answerCallbackQuery", data=urllib.parse.urlencode(payload).encode(), method="POST"), timeout=6)
    except Exception:
        pass

def _tg_sync_order_status(order_id: int, new_status: str):
    # Best-effort: re-render the TG message text + buttons for this order
    try:
        tok = _notif_token()
        if not tok:
            return
        db2 = SessionLocal()
        try:
            o = db2.query(Order).get(order_id)
            if not o:
                return
            items = []
            for oi in o.items:
                mi = db2.query(MenuItem).get(oi.menu_item_id)
                if mi:
                    items.append((mi.name_fa or mi.name, oi.quantity, mi.category))
            drinks = [(n, q) for n, q, c in items if c == "drink"]
            foods = [(n, q) for n, q, c in items if c == "food"]
            all_items = drinks + foods if drinks or foods else [(n, q) for n, q, _ in items]
        finally:
            db2.close()
        # We don't store message_ids, so we catch that by re-trying getUpdates is too heavy.
        # Instead we store last known msg ids in SiteSettings (cheap, stdlib). Ponytail: keep simple; just best-effort here.
        # For now, we do NOT edit old messages — the webhook callback does the live edit on the tapped message itself.
        pass
    except Exception:
        pass

@app.post("/api/tg/webhook")
async def tg_webhook(request: Request):
    body = await request.json()
    cq = body.get("callback_query")
    if not cq:
        return {"ok": True}
    data = (cq.get("data") or "")
    cb_id = cq.get("id") or ""
    msg = cq.get("message") or {}
    chat_id = str((msg.get("chat") or {}).get("id") or "")
    msg_id = msg.get("message_id") or 0
    try:
        action, oid_s = data.split(":", 1)
        order_id = int(oid_s)
    except Exception:
        _tg_answer(_notif_token(), cb_id, "Bad button")
        return {"ok": True}
    tok = _notif_token()
    db = SessionLocal()
    try:
        o = db.query(Order).get(order_id)
        if not o:
            _tg_answer(tok, cb_id, "Order not found")
            return {"ok": True}
        # Split-aware: bar_start/kit_start/bar_done/kit_done affect only that side; legacy start/done affect whole order
        is_bar = action in ("bar_start", "bar_done")
        is_kit = action in ("kit_start", "kit_done")
        # Ensure split fields exist (backward compat: if null, infer from overall status)
        def _ensure():
            if o.bar_status is None and o.kitchen_status is None and o.status:
                # migrate legacy: if order had both cats, copy status to both; if one cat, only that side
                cats = set()
                for oi in o.items:
                    mi = db.query(MenuItem).get(oi.menu_item_id)
                    if mi: cats.add(mi.category)
                if "drink" in cats: o.bar_status = o.status
                if "food" in cats: o.kitchen_status = o.status
                if o.bar_status is None and "drink" not in cats: o.bar_status = None
                if o.kitchen_status is None and "food" not in cats: o.kitchen_status = None
        _ensure()
        changed = False
        if action in ("bar_start", "kit_start", "start"):
            if is_bar and (o.bar_status or "pending") == "pending":
                o.bar_status = "in_progress"; changed = True
            elif is_kit and (o.kitchen_status or "pending") == "pending":
                o.kitchen_status = "in_progress"; changed = True
            elif action == "start" and o.status == "pending":
                if o.bar_status is not None: o.bar_status = "in_progress"
                if o.kitchen_status is not None: o.kitchen_status = "in_progress"
                o.status = "in_progress"; changed = True
            _tg_answer(tok, cb_id, "Started")
        elif action in ("bar_done", "kit_done", "done"):
            if is_bar and (o.bar_status or "pending") in ("pending", "in_progress"):
                o.bar_status = "ready"; changed = True
            elif is_kit and (o.kitchen_status or "pending") in ("pending", "in_progress"):
                o.kitchen_status = "ready"; changed = True
            elif action == "done" and o.status in ("pending", "in_progress"):
                if o.bar_status is not None: o.bar_status = "ready"
                if o.kitchen_status is not None: o.kitchen_status = "ready"
                o.status = "ready"; changed = True
            _tg_answer(tok, cb_id, "Done")
        else:
            _tg_answer(tok, cb_id, "Unknown")
            return {"ok": True}
        if changed:
            # recompute overall
            bs = o.bar_status if o.bar_status else None
            ks = o.kitchen_status if o.kitchen_status else None
            # need to handle "" from TEXT DEFAULT '' migration
            if bs == "": bs = None
            if ks == "": ks = None
            if bs == "" : bs = None
            if o.bar_status == "": o.bar_status = None
            if o.kitchen_status == "": o.kitchen_status = None
            overall = _split_overall(o.bar_status, o.kitchen_status) if (o.bar_status is not None or o.kitchen_status is not None) else o.status
            if overall != o.status:
                o.status = overall
            db.commit()
            await broadcast("status_update", {"order_id": order_id, "status": o.status, "bar_status": o.bar_status, "kitchen_status": o.kitchen_status})
        # Live-edit the tapped message to reflect its side's new status + buttons
        new_text = None
        try:
            items = []
            for oi in o.items:
                mi = db.query(MenuItem).get(oi.menu_item_id)
                if mi:
                    items.append((mi.name_fa or mi.name, oi.quantity, mi.category))
            if is_bar:
                side_items = [(n, q) for n, q, c in items if c == "drink"]
                side_s = o.bar_status or "pending"
                new_text = _order_text_split(order_id, o.table_number, side_items or [(n, q) for n, q, _ in items], side_s)
                kb = _order_kb_split(order_id, "bar", side_s)
            elif is_kit:
                side_items = [(n, q) for n, q, c in items if c == "food"]
                side_s = o.kitchen_status or "pending"
                new_text = _order_text_split(order_id, o.table_number, side_items or [(n, q) for n, q, _ in items], side_s)
                kb = _order_kb_split(order_id, "kitchen", side_s)
            else:
                for n, q, _ in items:
                    pass
                plain = [(n, q) for n, q, _ in items]
                new_text = _order_text(order_id, o.table_number, plain, o.status)
                kb = _order_kb(order_id, o.status)
        except Exception:
            new_text = None; kb = None
        if new_text and chat_id and msg_id:
            _tg_edit(tok, chat_id, msg_id, new_text, kb)
    finally:
        db.close()
    return {"ok": True}

@app.get("/api/staff/{staff_id}/stats")
def staff_stats(staff_id: int, days: int = Query(7, ge=1, le=90), role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    s = db.query(Staff).get(staff_id)
    if not s:
        raise HTTPException(404, "Staff not found")
    OFFSET = timedelta(hours=3, minutes=30)
    from sqlalchemy import text
    has_col = False
    with engine.connect() as conn:
        try:
            conn.execute(text("SELECT closed_by_staff_id FROM closed_orders LIMIT 0"))
            has_col = True
        except Exception:
            has_col = False
    rows = db.query(ClosedOrder).all()
    def belongs(c):
        if has_col and getattr(c, "closed_by_staff_id", None) == staff_id:
            return True
        return c.closed_by == s.role
    mine = [c for c in rows if belongs(c)]
    today = (datetime.utcnow() + OFFSET).date()
    day_map = {}
    total_rev = 0; total_orders = 0
    for c in mine:
        d = (c.closed_at + OFFSET).date() if c.closed_at else today
        day_map[d] = day_map.get(d, {"revenue": 0, "orders": 0})
        day_map[d]["revenue"] += float(c.total_price or 0)
        day_map[d]["orders"] += 1
        total_rev += float(c.total_price or 0)
        total_orders += 1
    history = []
    for i in range(days - 1, -1, -1):
        day = today - timedelta(days=i)
        v = day_map.get(day, {"revenue": 0, "orders": 0})
        history.append({"date": day.isoformat(), "revenue": round(v["revenue"], 2), "orders": v["orders"]})
    return {"staff": {"id": s.id, "name": s.name, "role": s.role, "is_active": s.is_active}, "total_revenue": round(total_rev, 2), "total_orders": total_orders, "history": history}



# --- Menu API ---
@app.get("/api/menu")
def get_menu(db: Session = Depends(get_db)):
    items = db.query(MenuItem).filter(MenuItem.is_active == True).order_by(MenuItem.category, MenuItem.subcategory, MenuItem.name).all()
    return [{"id": i.id, "name": i.name, "name_fa": i.name_fa or "", "category": i.category, "subcategory": i.subcategory, "price": i.price, "image": i.image or "", "description": i.description or ""} for i in items]


@app.get("/menu-data.js")
def menu_data_js(db: Session = Depends(get_db)):
    """menu.riracafe.ir loads this over its bundled menu-data.js via plain script tag
    (no CORS needed; bundled copy stays as offline fallback).
    ponytail: site_layout/site_featured live in site_settings; upgrade path =
    display_order + is_featured columns on menu_items."""
    def _get(key: str, default: str = "") -> str:
        row = db.query(SiteSettings).filter(SiteSettings.key == key).first()
        return row.value if row else default
    try:
        layout = json.loads(_get("site_layout") or "{}")
    except Exception:
        layout = {}
    try:
        featured = {str(x).strip().lower() for x in json.loads(_get("site_featured") or "[]")}
    except Exception:
        featured = set()
    rows = [r for r in db.query(MenuItem).all()
            if r.is_active is not False and (r.subcategory or "") != "صبحانه"]

    def payload(r) -> dict:
        p = r.price or 0
        item = {"n": r.name_fa or r.name, "en": r.name,
                "p": int(p) if float(p).is_integer() else p,
                "d": r.description or "", "img": r.image or ""}
        if r.name.strip().lower() in featured:
            item["s"] = 1
        return item

    by_en = {r.name.strip().lower(): r for r in rows}
    sections, used = [], set()
    for sec in layout.get("sections", []):
        cats = []
        for cat in sec.get("categories", []):
            items = []
            for en in cat.get("items", []):
                r = by_en.get(str(en).strip().lower())
                if r is not None:
                    items.append(payload(r))
                    used.add(r.id)
            if items:
                cats.append({"name": cat.get("name", ""), "items": items})
        if cats:
            sections.append({"id": sec.get("id", ""), "title": sec.get("title", ""),
                             "icon": sec.get("icon", ""), "categories": cats})
    # items not in the layout (soft drinks, future additions) go under سایر — never silently hidden
    leftovers = [r for r in rows if r.id not in used]
    for cat, title, icon, sec_id in (
        ("drink", "کافه", "https://riracafe.menusaz.com/Media_folder/4518/1762619683_AF_IMG_1703332453.png", "cafe"),
        ("food", "رستوران", "https://riracafe.menusaz.com/Media_folder/4518/1762619703_AF_IMG_1703332449.png", "restaurant"),
    ):
        items = [payload(r) for r in leftovers if r.category == cat]
        if not items:
            continue
        sec = next((s for s in sections if s["id"] == sec_id), None)
        if sec is None:
            sec = {"id": sec_id, "title": title, "icon": icon, "categories": []}
            sections.append(sec)
        sec["categories"].append({"name": "سایر", "items": items})

    body = "var MENU_DATA = " + json.dumps({"sections": sections}, ensure_ascii=False) + ";"
    return Response(content=body, media_type="application/javascript",
                    headers={"Cache-Control": "no-store"})


class MenuItemCreate(BaseModel):
    name: str
    name_fa: str = ""
    category: str
    subcategory: str = ""
    price: float
    description: str = ""
    image: str = ""


@app.post("/api/menu")
def create_menu_item(body: MenuItemCreate, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    item = MenuItem(
        name=body.name,
        name_fa=body.name_fa,
        category=body.category,
        subcategory=body.subcategory,
        price=body.price,
        description=body.description,
        image=body.image,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    launch_price_sync()
    return {"ok": True, "id": item.id}


@app.put("/api/menu/{item_id}")
def update_menu_item(item_id: int, body: MenuItemCreate, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    item = db.query(MenuItem).get(item_id)
    if not item:
        raise HTTPException(404, "Menu item not found")
    item.name = body.name
    item.name_fa = body.name_fa
    item.category = body.category
    item.subcategory = body.subcategory
    item.price = body.price
    item.description = body.description
    item.image = body.image
    db.commit()
    launch_price_sync()
    return {"ok": True}


@app.delete("/api/menu/{item_id}")
def delete_menu_item(item_id: int, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    item = db.query(MenuItem).get(item_id)
    if not item:
        raise HTTPException(404, "Menu item not found")
    item.is_active = False
    db.commit()
    launch_price_sync()
    return {"ok": True}


@app.patch("/api/menu/{item_id}")
def update_menu_price(item_id: int, body: PriceUpdate, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    item = db.query(MenuItem).get(item_id)
    if not item:
        raise HTTPException(404, "Menu item not found")
    item.price = body.price
    db.commit()
    launch_price_sync()
    return {"ok": True, "id": item.id, "name": item.name, "new_price": item.price}


# --- Orders API ---
@app.post("/api/upload-menu-image")
async def upload_menu_image(file: UploadFile = File(...), role: str = Depends(require_auth(["manager"]))):
    import os, uuid
    upload_dir = "/opt/cafe-order-router/static/menu-images"
    os.makedirs(upload_dir, exist_ok=True)
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
        raise HTTPException(status_code=400, detail="Invalid file type")
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(upload_dir, filename)
    data = await file.read()
    with open(filepath, "wb") as f:
        f.write(data)
    return {"ok": True, "filename": filename}



@app.post("/api/orders")
async def create_order(order: OrderCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    if not order.items:
        raise HTTPException(400, "Order must have at least one item")

    phone = _normalize_mobile(order.customer_phone)
    # trust boundary: online orders must carry a reachable phone (SMS receipt + contact)
    if order.table_number == "online" and not phone:
        raise HTTPException(400, "Valid phone number required for online orders (e.g. 09121234567)")

    # Check for existing active orders on this table
    # ponytail: 'online' is shared by ALL customers so concurrent online orders are allowed;
    # ceiling = per-customer order token to block the same customer double-ordering.
    if order.table_number != "online":
        existing = db.query(Order).filter(
            Order.table_number == order.table_number,
            Order.status.notin_(["paid"])
        ).first()
        if existing:
            raise HTTPException(400, f"Table {order.table_number} already has an active order (#{existing.id}). Complete or cancel it first.")

    new_order = Order(table_number=order.table_number, notes=order.notes,
                      customer_phone=phone)
    db.add(new_order)
    db.flush()
    for item in order.items:
        db.add(OrderItem(order_id=new_order.id, menu_item_id=item.menu_item_id, quantity=item.quantity))
    # split init: set bar/kitchen status per items present (so mixed orders start split)
    cats = set()
    for item in order.items:
        mi = db.query(MenuItem).get(item.menu_item_id)
        if mi: cats.add(mi.category)
    if "drink" in cats: new_order.bar_status = "pending"
    if "food" in cats: new_order.kitchen_status = "pending"
    db.commit()
    db.refresh(new_order)
    await broadcast("new_order", {"order_id": new_order.id, "table": new_order.table_number, "bar_status": new_order.bar_status, "kitchen_status": new_order.kitchen_status})
    # Notification Center: fan out each item to its station's Telegram
    # ponytail: ONLINE orders notify only AFTER payment approval (see verify-payment);
    # runs as a background task so create returns in ~0.05s instead of ~8.8s (4 sync TG sends).
    # ceiling = queue/worker if notify volume ever grows.
    if order.table_number != "online":
        try:
            by_cat = {"drink": [], "food": []}
            for item in order.items:
                mi = db.query(MenuItem).get(item.menu_item_id)
                if mi:
                    by_cat.setdefault(mi.category, []).append((mi.name_fa or mi.name, item.quantity))
            background.add_task(notify_new_order, new_order.table_number, new_order.id, by_cat)
        except Exception:
            pass
        # Optional: SMS staff on new order (parallels Telegram; off by default)
        try:
            if _sms_setting("SMS_STAFF_ENABLED") == "1":
                staff_phone = _sms_setting("SMS_STAFF_PHONE")
                if staff_phone:
                    background.add_task(_sms_send, staff_phone, f"🔔 سفارش جدید #{_fa_digits(new_order.id)}\nمیز: {new_order.table_number}\nلغو11")
        except Exception:
            pass
    return {"id": new_order.id, "status": "pending", "bar_status": new_order.bar_status, "kitchen_status": new_order.kitchen_status}


@app.get("/api/orders")
def get_orders(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    role: str = Depends(require_auth(["waiter", "barista", "kitchen", "cashier", "manager"])),
    db: Session = Depends(get_db),
):
    q = db.query(Order).filter(Order.status.notin_(["paid"]))
    if status:
        q = q.filter(Order.status == status)
    orders = q.order_by(Order.created_at.desc()).all()
    result = []
    for o in orders:
        items = []
        has_category = {"drink": False, "food": False}
        for oi in o.items:
            mi = db.query(MenuItem).get(oi.menu_item_id)
            if mi:
                items.append({"menu_item_id": mi.id, "name": mi.name, "category": mi.category, "quantity": oi.quantity, "price": mi.price})
                has_category[mi.category] = True
        if category:
            if category == "drink" and not has_category["drink"]:
                continue
            if category == "food" and not has_category["food"]:
                continue
        total = sum(i["price"] * i["quantity"] for i in items)
        result.append({
            "id": o.id,
            "table_number": o.table_number,
            "created_at": o.created_at.isoformat(),
            "status": o.status,
            "bar_status": getattr(o, "bar_status", None) or None,
            "kitchen_status": getattr(o, "kitchen_status", None) or None,
            "notes": o.notes,
            "items": items,
            "total": round(total, 2),
        })
    return result


@app.get("/api/orders/{order_id}/track")
def track_order(order_id: int, db: Session = Depends(get_db)):
    # Public, minimal: customers poll their OWN order. No names/phones/cards (privacy F4).
    o = db.query(Order).get(order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    items = []
    for oi in o.items:
        mi = db.query(MenuItem).get(oi.menu_item_id)
        if mi:
            items.append({"menu_item_id": mi.id, "name": mi.name, "category": mi.category, "quantity": oi.quantity, "price": mi.price})
    total = sum(i["price"] * i["quantity"] for i in items)
    status = o.status
    # payment verified but stations not started yet: don't send the customer
    # backwards to "waiting for verification" (F3)
    if status == "pending" and getattr(o, "card_number", ""):
        status = "confirmed"
    return {
        "id": o.id,
        "status": status,
        "bar_status": getattr(o, "bar_status", None) or None,
        "kitchen_status": getattr(o, "kitchen_status", None) or None,
        "items": items,
        "total": round(total, 2),
    }


@app.patch("/api/orders/{order_id}")
async def update_order_status(order_id: int, update: StatusUpdate, role: str = Depends(require_auth(["barista", "kitchen", "manager"])), db: Session = Depends(get_db)):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    # split-aware: if this order is split, flipping overall status flips both sides
    bs = getattr(order, "bar_status", None); ks = getattr(order, "kitchen_status", None)
    if (bs or ks) and update.status in ("pending", "in_progress", "ready"):
        if order.bar_status is not None: order.bar_status = update.status
        if order.kitchen_status is not None: order.kitchen_status = update.status
    order.status = update.status
    db.commit()
    await broadcast("status_update", {"order_id": order_id, "status": update.status, "bar_status": order.bar_status, "kitchen_status": order.kitchen_status})
    _tg_sync_order_status(order_id, update.status)
    return {"ok": True}


@app.patch("/api/orders/{order_id}/station")
async def update_station_status(order_id: int, request: Request, role: str = Depends(require_auth(["manager", "barista", "kitchen"])), db: Session = Depends(get_db)):
    body = await request.json()
    side = (body.get("side") or "").lower()  # bar | kitchen
    status = (body.get("status") or "").lower()  # pending | in_progress | ready
    if side not in ("bar", "kitchen") or status not in ("pending", "in_progress", "ready"):
        raise HTTPException(400, "side must be bar/kitchen and status pending/in_progress/ready")
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    if side == "bar": order.bar_status = status
    else: order.kitchen_status = status
    # normalize "" from TEXT DEFAULT ''
    if order.bar_status == "": order.bar_status = None
    if order.kitchen_status == "": order.kitchen_status = None
    bar_s = order.bar_status if order.bar_status not in (None, "") else None
    kit_s = order.kitchen_status if order.kitchen_status not in (None, "") else None
    if bar_s is not None or kit_s is not None:
        order.status = _split_overall(bar_s, kit_s)
    else:
        order.status = status
    db.commit()
    await broadcast("status_update", {"order_id": order_id, "status": order.status, "bar_status": order.bar_status, "kitchen_status": order.kitchen_status})
    return {"ok": True, "status": order.status, "bar_status": order.bar_status, "kitchen_status": order.kitchen_status}


@app.patch("/api/orders/{order_id}/table")
async def update_order_table(order_id: int, update: TableUpdate, role: str = Depends(require_auth(["waiter", "manager"])), db: Session = Depends(get_db)):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    old_table = order.table_number
    order.table_number = update.table_number
    db.commit()
    await broadcast("status_update", {"order_id": order_id, "status": order.status})
    return {"ok": True, "old_table": old_table, "new_table": order.table_number}


@app.get("/api/settings")
def get_settings(role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    settings = db.query(SiteSettings).all()
    return {s.key: s.value for s in settings}


@app.put("/api/settings")
async def update_settings(request: Request, role: str = Depends(require_auth(["manager"]))):
    body = await request.json()
    db_session = SessionLocal()
    for k, v in body.items():
        existing = db_session.query(SiteSettings).filter(SiteSettings.key == k).first()
        if existing:
            existing.value = v
        else:
            db_session.add(SiteSettings(key=k, value=str(v)))
    db_session.commit()
    db_session.close()
    return {"ok": True}


@app.put("/api/orders/{order_id}")
async def update_order(order_id: int, update: OrderUpdate, db: Session = Depends(get_db), role: str = Depends(require_auth(["manager", "waiter", "barista"]))):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    # Delete existing items
    db.query(OrderItem).filter(OrderItem.order_id == order_id).delete()

    # Add new items
    for item in update.items:
        db.add(OrderItem(order_id=order_id, menu_item_id=item.menu_item_id, quantity=item.quantity))

    order.notes = update.notes
    db.commit()

    # Broadcast update
    items_data = []
    for item in update.items:
        mi = db.query(MenuItem).get(item.menu_item_id)
        if mi:
            items_data.append({"name": mi.name, "category": mi.category, "quantity": item.quantity, "price": mi.price})
    total = sum(i["price"] * i["quantity"] for i in items_data)

    await broadcast("status_update", {"order_id": order_id, "status": order.status})
    return {"ok": True, "total": round(total, 2)}


# --- Cashier: close & archive ---
@app.post("/api/orders/{order_id}/close")
async def close_order(order_id: int, body: CloseOrder, role: str = Depends(require_auth(["waiter", "cashier", "manager"])), db: Session = Depends(get_db)):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    if order.status != "ready":
        raise HTTPException(400, "Only 'ready' orders can be closed")
    items_data = []
    total = 0.0
    for oi in order.items:
        mi = db.query(MenuItem).get(oi.menu_item_id)
        if mi:
            items_data.append({"name": mi.name, "category": mi.category, "quantity": oi.quantity, "price": mi.price})
            total += mi.price * oi.quantity
    closed = ClosedOrder(
        original_order_id=order.id,
        table_number=order.table_number,
        total_price=round(total, 2),
        items_json=json.dumps(items_data),
        closed_by=body.closed_by,
    )
    db.add(closed)
    order.status = "paid"
    db.commit()
    await broadcast("order_closed", {"order_id": order_id})
    # SMS receipt for dine-in/QR orders closed by cashier (once per order)
    try:
        _sms_receipt_once(order.id, getattr(order, "customer_phone", ""), total)
    except Exception:
        pass
    return {"ok": True, "total": round(total, 2)}


# --- Payment Verification (Online Orders) ---
@app.post("/api/orders/{order_id}/submit-payment")
async def submit_payment(order_id: int, body: PaymentSubmit, db: Session = Depends(get_db)):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    # ponytail: payment_rejected allowed back in so the customer can retry their receipt
    if order.status not in ("pending", "payment_rejected"):
        raise HTTPException(400, "Order is not awaiting payment submission")

    # Store payment info in notes
    last4 = body.card_number[-4:] if len(body.card_number) >= 4 else body.card_number
    order.card_number = f"****-****-****-{last4}"
    order.card_holder = body.card_holder
    order.status = "awaiting_verification"

    # Save receipt image to disk
    import base64
    import os
    receipt_dir = "/opt/cafe-order-router/receipts"
    os.makedirs(receipt_dir, exist_ok=True)
    receipt_filename = f"receipt_{order_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.png"
    receipt_path = os.path.join(receipt_dir, receipt_filename)
    try:
        img_data = base64.b64decode(body.payment_proof.split(',')[1] if ',' in body.payment_proof else body.payment_proof)
        with open(receipt_path, 'wb') as f:
            f.write(img_data)
    except Exception as e:
        print(f"Error saving receipt: {e}")

    db.commit()

    await broadcast("payment_submitted", {"order_id": order_id, "table": order.table_number})
    return {"ok": True, "message": "Payment submitted, awaiting verification"}


@app.get("/api/receipt/{order_id}")
def get_receipt(order_id: int, role: str = Depends(require_auth(["waiter", "cashier", "manager"]))):
    import os
    receipt_dir = "/opt/cafe-order-router/receipts"
    if not os.path.exists(receipt_dir):
        raise HTTPException(404, "No receipts found")
    for f in os.listdir(receipt_dir):
        if f.startswith(f"receipt_{order_id}_"):
            return FileResponse(os.path.join(receipt_dir, f))
    raise HTTPException(404, "Receipt not found")


@app.get("/api/orders/pending-verification")
def get_pending_verification(role: str = Depends(require_auth(["waiter", "cashier", "manager"])), db: Session = Depends(get_db)):
    orders = db.query(Order).filter(Order.status == "awaiting_verification").all()
    result = []
    for o in orders:
        items = []
        for oi in o.items:
            mi = db.query(MenuItem).get(oi.menu_item_id)
            if mi:
                items.append({"menu_item_id": mi.id, "name": mi.name, "category": mi.category, "quantity": oi.quantity, "price": mi.price})
        total = sum(i["price"] * i["quantity"] for i in items)
        result.append({
            "id": o.id,
            "table_number": o.table_number,
            "created_at": o.created_at.isoformat(),
            "status": o.status,
            "notes": o.notes,
            "card_number": getattr(o, 'card_number', '') or '',
            "card_holder": getattr(o, 'card_holder', '') or '',
            "items": items,
            "total": round(total, 2),
        })
    return result


@app.post("/api/orders/{order_id}/verify-payment")
async def verify_payment(order_id: int, body: PaymentConfirm, background: BackgroundTasks, role: str = Depends(require_auth(["waiter", "manager"])), db: Session = Depends(get_db)):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    if order.status != "awaiting_verification":
        raise HTTPException(400, "Order is not awaiting verification")

    if body.confirmed:
        order.status = "pending"  # Now goes to barista/kitchen
        await broadcast("status_update", {"order_id": order_id, "status": "pending"})
        await broadcast("payment_verified", {"order_id": order_id, "table": order.table_number})
        # online: payment approved -> NOW notify staff (create skips notify for online)
        if order.table_number == "online":
            try:
                by_cat = {"drink": [], "food": []}
                for oi in order.items:
                    mi = db.query(MenuItem).get(oi.menu_item_id)
                    if mi:
                        by_cat.setdefault(mi.category, []).append((mi.name_fa or mi.name, oi.quantity))
                background.add_task(notify_new_order, order.table_number, order.id, by_cat)
            except Exception:
                pass
        # SMS receipt to customer (best-effort, never blocks, once per order)
        try:
            total = sum((db.query(MenuItem).get(oi.menu_item_id).price or 0) * oi.quantity
                        for oi in order.items if db.query(MenuItem).get(oi.menu_item_id))
            background.add_task(_sms_receipt_once, order.id, getattr(order, "customer_phone", ""), total)
        except Exception:
            pass
    else:
        order.status = "payment_rejected"
        await broadcast("status_update", {"order_id": order_id, "status": "payment_rejected"})

    db.commit()
    return {"ok": True, "status": order.status}


@app.patch("/api/orders/{order_id}/payment-details")
async def update_payment_details(order_id: int, request: Request, role: str = Depends(require_auth(["manager", "cashier"])), db: Session = Depends(get_db)):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    body = await request.json()
    if "card_number" in body:
        order.card_number = body["card_number"]
    if "card_holder" in body:
        order.card_holder = body["card_holder"]
    db.commit()
    return {"ok": True}
# --- Archive API ---
@app.get("/api/archive")
def get_archive(role: str = Depends(require_auth(["manager", "accountant"])), db: Session = Depends(get_db)):
    closed = db.query(ClosedOrder).order_by(ClosedOrder.closed_at.desc()).all()
    return [
        {
            "id": c.id,
            "original_order_id": c.original_order_id,
            "table_number": c.table_number,
            "total_price": c.total_price,
            "items": json.loads(c.items_json),
            "closed_at": c.closed_at.isoformat(),
            "closed_by": c.closed_by,
        }
        for c in closed
    ]


@app.delete("/api/archive/{archive_id}")
def delete_archive(archive_id: int, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    closed = db.query(ClosedOrder).get(archive_id)
    if not closed:
        raise HTTPException(404, "Archive entry not found")
    db.delete(closed)
    db.commit()
    return {"ok": True}


@app.delete("/api/orders/{order_id}")
async def delete_order(order_id: int, role: str = Depends(require_auth(["waiter", "manager"])), db: Session = Depends(get_db)):
    order = db.query(Order).get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    db.query(OrderItem).filter(OrderItem.order_id == order_id).delete()
    db.delete(order)
    db.commit()
    await broadcast("order_closed", {"order_id": order_id})
    # remove the Telegram notification(s) so it doesn't linger
    _tg_delete_order_msgs(order_id)
    return {"ok": True}


# --- Daily Sales Summary ---
@app.get("/api/daily-sales")
def get_daily_sales(role: str = Depends(require_auth(["cashier", "manager", "accountant"])), db: Session = Depends(get_db)):
    today = datetime.utcnow().date()
    today_start = datetime.combine(today, datetime.min.time())
    closed = db.query(ClosedOrder).filter(ClosedOrder.closed_at >= today_start).all()

    total_revenue = sum(c.total_price for c in closed)
    total_orders = len(closed)

    # Item breakdown
    item_counts = {}
    for c in closed:
        items = json.loads(c.items_json)
        for item in items:
            name = item["name"]
            qty = item["quantity"]
            price = item["price"]
            if name not in item_counts:
                item_counts[name] = {"quantity": 0, "revenue": 0, "price": price}
            item_counts[name]["quantity"] += qty
            item_counts[name]["revenue"] += price * qty

    # Sort by quantity sold
    top_items = sorted(item_counts.items(), key=lambda x: x[1]["quantity"], reverse=True)

    # Revenue by category
    drink_revenue = 0
    food_revenue = 0
    for c in closed:
        items = json.loads(c.items_json)
        for item in items:
            if item["category"] == "drink":
                drink_revenue += item["price"] * item["quantity"]
            else:
                food_revenue += item["price"] * item["quantity"]

    return {
        "date": today.isoformat(),
        "total_revenue": round(total_revenue, 2),
        "total_orders": total_orders,
        "drink_revenue": round(drink_revenue, 2),
        "food_revenue": round(food_revenue, 2),
        "top_items": [{"name": name, "quantity": data["quantity"], "revenue": round(data["revenue"], 2)} for name, data in top_items[:15]],
    }


@app.get("/api/sales/daily")
def get_sales_daily(role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    # Manager analytics: yesterday's sales vs same day last week, peak hours,
    # and an anomaly flag. Tehran = UTC+3:30. Reuses price_watchdog/manager_report logic.
    OFFSET = timedelta(hours=3, minutes=30)

    def bounds(tehran_date):
        start = datetime.combine(tehran_date, datetime.min.time()) - OFFSET
        return start, start + timedelta(days=1)

    def rev(rows):
        return sum((r.total_price or 0) for r in rows)

    today = (datetime.utcnow() + OFFSET).date()
    y = today - timedelta(days=1)
    ys, ye = bounds(y)
    rows = db.query(ClosedOrder).filter(ClosedOrder.closed_at >= ys, ClosedOrder.closed_at < ye).all()
    r_yest = rev(rows)

    ls, le = bounds(y - timedelta(days=7))
    r_lw = rev(db.query(ClosedOrder).filter(ClosedOrder.closed_at >= ls, ClosedOrder.closed_at < le).all())
    delta = round((r_yest - r_lw) / r_lw * 100, 1) if r_lw else 0

    buckets = {i: 0.0 for i in range(0, 24, 2)}
    for r in rows:
        t = (r.closed_at + OFFSET)
        buckets[(t.hour // 2) * 2] += (r.total_price or 0)
    peaks = [{"window": f"{b:02d}:00-{(b+2)%24:02d}:00", "revenue": round(v)}
             for b, v in sorted(buckets.items(), key=lambda x: -x[1])[:3] if v > 0]

    base = []
    for k in range(2, 9):
        bs, be = bounds(y - timedelta(days=k))
        base.append(rev(db.query(ClosedOrder).filter(ClosedOrder.closed_at >= bs, ClosedOrder.closed_at < be).all()))
    avg7 = sum(base) / len(base) if base else 0
    anomaly = (abs(r_yest - avg7) / avg7) >= 0.40 if avg7 else False

    return {
        "date": y.isoformat(),
        "revenue": round(r_yest, 2),
        "orders": len(rows),
        "vs_last_week_pct": delta,
        "peak_hours": peaks,
        "anomaly": anomaly,
        "anomaly_avg7": round(avg7, 2),
    }


@app.get("/api/sales/weekly")
def get_sales_weekly(role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    # This week (Sat->Fri, Friday=week end) vs last week, plus daily revenue chart.
    OFFSET = timedelta(hours=3, minutes=30)
    DOW = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]

    def bounds(tehran_date):
        start = datetime.combine(tehran_date, datetime.min.time()) - OFFSET
        return start, start + timedelta(days=1)

    def rev(rows):
        return sum((r.total_price or 0) for r in rows)

    today = (datetime.utcnow() + OFFSET).date()
    iran_dow = (today.weekday() + 2) % 7  # Sat=0 .. Fri=6
    ws = today - timedelta(days=iran_dow)
    wss, wse = bounds(ws)
    lss, lse = bounds(ws - timedelta(days=7))

    this_rows = db.query(ClosedOrder).filter(ClosedOrder.closed_at >= wss, ClosedOrder.closed_at < wse).all()
    last_rows = db.query(ClosedOrder).filter(ClosedOrder.closed_at >= lss, ClosedOrder.closed_at < lse).all()
    this_total = rev(this_rows)
    last_total = rev(last_rows)
    delta = round((this_total - last_total) / last_total * 100, 1) if last_total else 0

    daily = []
    for i in range(7):
        d = ws + timedelta(days=i)
        bs, be = bounds(d)
        v = rev(db.query(ClosedOrder).filter(ClosedOrder.closed_at >= bs, ClosedOrder.closed_at < be).all())
        daily.append({"day": DOW[i], "revenue": round(v, 2), "date": d.isoformat()})

    return {
        "week_start": ws.isoformat(),
        "week_end": (ws + timedelta(days=6)).isoformat(),
        "this_week": round(this_total, 2),
        "last_week": round(last_total, 2),
        "delta_pct": delta,
        "daily": daily,
    }


# --- Stats API ---
@app.get("/api/stats")
def get_stats(role: str = Depends(require_auth(["cashier", "manager", "accountant"])), db: Session = Depends(get_db)):
    today = datetime.utcnow().date()
    today_orders = db.query(Order).filter(Order.created_at >= datetime.combine(today, datetime.min.time())).count()
    today_closed = db.query(ClosedOrder).filter(ClosedOrder.closed_at >= datetime.combine(today, datetime.min.time())).all()
    revenue = sum(c.total_price for c in today_closed)
    return {
        "orders_today": today_orders,
        "revenue_today": round(revenue, 2),
        "closed_today": len(today_closed),
    }


@app.get("/api/staff-stats/{role}")
def get_staff_stats(role: str, auth_role: str = Depends(require_auth(["barista", "kitchen", "manager"])), db: Session = Depends(get_db)):
    today = datetime.utcnow().date()
    today_start = datetime.combine(today, datetime.min.time())

    # Get all closed orders today
    today_closed = db.query(ClosedOrder).filter(ClosedOrder.closed_at >= today_start).all()

    # Parse items and filter by role
    total_items_made = 0
    total_revenue = 0
    item_counts = {}

    for c in today_closed:
        items = json.loads(c.items_json)
        for item in items:
            if role == "barista" and item["category"] == "drink":
                total_items_made += item["quantity"]
                total_revenue += item["price"] * item["quantity"]
                name = item["name"]
                item_counts[name] = item_counts.get(name, 0) + item["quantity"]
            elif role == "kitchen" and item["category"] == "food":
                total_items_made += item["quantity"]
                total_revenue += item["price"] * item["quantity"]
                name = item["name"]
                item_counts[name] = item_counts.get(name, 0) + item["quantity"]

    # Top items
    top_items = sorted(item_counts.items(), key=lambda x: x[1], reverse=True)[:5]

    # Total orders completed
    orders_completed = len(today_closed)

    # Get last 7 days activity
    weekly_data = []
    for i in range(6, -1, -1):
        day = today - __import__('datetime').timedelta(days=i)
        day_start = datetime.combine(day, datetime.min.time())
        day_end = datetime.combine(day, datetime.max.time())
        day_closed = db.query(ClosedOrder).filter(
            ClosedOrder.closed_at >= day_start,
            ClosedOrder.closed_at <= day_end
        ).all()
        day_items = 0
        for c in day_closed:
            for item in json.loads(c.items_json):
                if (role == "barista" and item["category"] == "drink") or \
                   (role == "kitchen" and item["category"] == "food"):
                    day_items += item["quantity"]
        weekly_data.append({
            "day": day.strftime("%a"),
            "date": day.isoformat(),
            "items": day_items,
        })

    # Fun messages based on performance
    if total_items_made == 0:
        motivation = "Ready to serve! Let's get started!"
    elif total_items_made < 10:
        motivation = "Good start! Keep it going!"
    elif total_items_made < 25:
        motivation = "You're on fire! Great work!"
    elif total_items_made < 50:
        motivation = "Absolutely crushing it today!"
    else:
        motivation = "LEGENDARY PERFORMANCE! You're unstoppable!"

    # Rank based on items made
    if total_items_made == 0:
        rank = "Newcomer"
    elif total_items_made < 10:
        rank = "Apprentice"
    elif total_items_made < 25:
        rank = "Pro"
    elif total_items_made < 50:
        rank = "Master"
    else:
        rank = "Champion"

    return {
        "role": role,
        "date": today.isoformat(),
        "items_made_today": total_items_made,
        "revenue_generated": round(total_revenue, 2),
        "orders_completed": orders_completed,
        "top_items": [{"name": name, "count": count} for name, count in top_items],
        "weekly_activity": weekly_data,
        "motivation": motivation,
        "rank": rank,
    }


# --- Tables Status API ---
ALL_TABLES = ["1-F", "1-N", "2", "3", "4", "5", "6", "7", "8", "TAKEAWAY"]

@app.get("/api/tables")
def get_table_status(role: str = Depends(require_auth(["waiter", "cashier", "manager"])), db: Session = Depends(get_db)):
    active_orders = db.query(Order).filter(Order.status.notin_(["paid"])).all()
    table_orders = {}
    for o in active_orders:
        items = []
        for oi in o.items:
            mi = db.query(MenuItem).get(oi.menu_item_id)
            if mi:
                items.append({"menu_item_id": mi.id, "name": mi.name, "category": mi.category, "quantity": oi.quantity, "price": mi.price})
        total = sum(i["price"] * i["quantity"] for i in items)
        if o.table_number not in table_orders:
            table_orders[o.table_number] = []
        table_orders[o.table_number].append({
            "id": o.id,
            "status": o.status,
            "items": items,
            "total": round(total, 2),
            "created_at": o.created_at.isoformat(),
        })

    result = []
    for t in ALL_TABLES:
        orders = table_orders.get(t, [])
        status = "free"
        if orders:
            statuses = [o["status"] for o in orders]
            if "pending" in statuses:
                status = "pending"
            elif "in_progress" in statuses:
                status = "in_progress"
            elif "ready" in statuses:
                status = "ready"
        result.append({
            "table": t,
            "area": "Outdoor" if t.startswith("1") or t in ["2", "3"] else "Indoor",
            "status": status,
            "orders": orders,
            "order_count": len(orders),
        })
    return result


# --- Inventory API ---
@app.get("/api/inventory")
def get_inventory(category: Optional[str] = Query(None), role: str = Depends(require_auth(["manager", "accountant"])), db: Session = Depends(get_db)):
    q = db.query(InventoryItem).filter(InventoryItem.is_active == True)
    if category:
        q = q.filter(InventoryItem.category == category)
    items = q.order_by(InventoryItem.category, InventoryItem.name).all()
    return [
        {
            "id": i.id, "name": i.name, "category": i.category, "unit": i.unit,
            "quantity": i.quantity, "min_quantity": i.min_quantity,
            "cost_per_unit": i.cost_per_unit, "low_stock": i.quantity <= i.min_quantity,
            "updated_at": i.updated_at.isoformat() if i.updated_at else None,
        }
        for i in items
    ]


@app.post("/api/inventory")
def create_inventory_item(body: InventoryCreate, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    item = InventoryItem(**body.dict())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"ok": True, "id": item.id}


@app.patch("/api/inventory/{item_id}")
def update_inventory_item(item_id: int, body: InventoryUpdate, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    item = db.query(InventoryItem).get(item_id)
    if not item:
        raise HTTPException(404, "Inventory item not found")
    for field, value in body.dict(exclude_unset=True).items():
        setattr(item, field, value)
    item.updated_at = datetime.utcnow()
    db.commit()
    return {"ok": True}


@app.delete("/api/inventory/{item_id}")
def delete_inventory_item(item_id: int, role: str = Depends(require_auth(["manager"])), db: Session = Depends(get_db)):
    item = db.query(InventoryItem).get(item_id)
    if not item:
        raise HTTPException(404, "Inventory item not found")
    item.is_active = False
    db.commit()
    return {"ok": True}


@app.get("/api/inventory/low-stock")
def get_low_stock(role: str = Depends(require_auth(["manager", "accountant"])), db: Session = Depends(get_db)):
    items = db.query(InventoryItem).filter(
        InventoryItem.is_active == True,
        InventoryItem.quantity <= InventoryItem.min_quantity
    ).all()
    return [
        {"id": i.id, "name": i.name, "category": i.category, "quantity": i.quantity, "min_quantity": i.min_quantity, "unit": i.unit}
        for i in items
    ]


# --- SSE endpoint ---
@app.get("/api/orders/stream")
async def order_stream(role: str = Depends(require_auth(["waiter", "barista", "kitchen", "cashier", "manager"]))):
    queue: asyncio.Queue = asyncio.Queue()
    sse_queues.append(queue)

    async def generate():
        try:
            while True:
                msg = await queue.get()
                yield msg
        except asyncio.CancelledError:
            sse_queues.remove(queue)

    return StreamingResponse(generate(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
