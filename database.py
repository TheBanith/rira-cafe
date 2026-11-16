import os
from sqlalchemy import create_engine, Column, Integer, Text, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from datetime import datetime

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://cafeadmin:cafe2024secure@localhost:5432/cafe_order_router"
)
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


class RolePin(Base):
    __tablename__ = "role_pins"
    id = Column(Integer, primary_key=True, index=True)
    role = Column(Text, unique=True, nullable=False)  # waiter, barista, kitchen, cashier, manager
    pin = Column(Text, nullable=False)


class Staff(Base):
    __tablename__ = "staff"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(Text, nullable=False)
    role = Column(Text, nullable=False)  # waiter, barista, kitchen, cashier, manager
    pin = Column(Text, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class MenuItem(Base):
    __tablename__ = "menu_items"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(Text, nullable=False)
    name_fa = Column(Text, default="")          # Persian name
    category = Column(Text, nullable=False)       # "drink" or "food"
    subcategory = Column(Text, default="")        # e.g. "Coffee & Hot Drinks", "Burgers"
    price = Column(Float, nullable=False)
    is_active = Column(Boolean, default=True)
    image = Column(Text, default="")              # image filename
    description = Column(Text, default="")        # item description


class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    table_number = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    status = Column(Text, default="pending")  # pending / in_progress / ready / paid — overall (derived when split)
    bar_status = Column(Text, default=None)       # ponytail: split-order: bar side; None = no bar items
    kitchen_status = Column(Text, default=None)   # ponytail: split-order: kitchen side
    notes = Column(Text, default="")
    card_number = Column(Text, default="")   # masked card from online payment
    card_holder = Column(Text, default="")   # card holder name
    customer_phone = Column(Text, default="")  # for SMS receipt (09xxxxxxxxx)
    items = relationship("OrderItem", back_populates="order")


class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=False)
    quantity = Column(Integer, default=1)
    order = relationship("Order", back_populates="items")
    menu_item = relationship("MenuItem")


class ClosedOrder(Base):
    __tablename__ = "closed_orders"
    id = Column(Integer, primary_key=True, index=True)
    original_order_id = Column(Integer)
    table_number = Column(Text)
    total_price = Column(Float)
    items_json = Column(Text)
    closed_at = Column(DateTime, default=datetime.utcnow)
    closed_by = Column(Text, default="cashier")


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(Text, nullable=False)
    category = Column(Text, nullable=False)  # "coffee", "milk", "food_supplies", "packaging", "cleaning", "other"
    unit = Column(Text, default="pcs")  # pcs, kg, L, ml, packs
    quantity = Column(Float, default=0)
    min_quantity = Column(Float, default=0)  # low stock alert threshold
    cost_per_unit = Column(Float, default=0)
    is_active = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)



class SiteSettings(Base):
    __tablename__ = "site_settings"
    id = Column(Integer, primary_key=True, index=True)
    key = Column(Text, unique=True, nullable=False)
    value = Column(Text, default="")

def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
