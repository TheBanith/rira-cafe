from database import init_db, SessionLocal, MenuItem, RolePin, InventoryItem

ROLE_PINS = {
    "waiter": "ws1234",
    "barista": "hh1234",
    "kitchen": "ks1234",
    "cashier": "am1234",
    "manager": "mmd123",
    "accountant": "ac1234",
}

MENU_ITEMS = [
    # --- Drinks ---
    # Coffee & Hot Drinks
    {"name": "Dalgona", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 270},
    {"name": "Honey Long Black", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 215},
    {"name": "White Chocolate", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 260},
    {"name": "Espresso", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 160},
    {"name": "Espresso Romano", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 185},
    {"name": "Cinnamon Espresso", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 185},
    {"name": "Americano", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 210},
    {"name": "Con Panna", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 195},
    {"name": "Espresso Tonic", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 210},
    {"name": "Affogato", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 270},
    {"name": "Latte", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 240},
    {"name": "Mocha", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 260},
    {"name": "Cappuccino", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 220},
    {"name": "Hot Lotus", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 260},
    {"name": "Hot Chocolate", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 250},
    {"name": "Chocolate Pops", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 240},
    {"name": "Caramel Macchiato", "category": "drink", "subcategory": "Coffee & Hot Drinks", "price": 250},
    # Traditional Persian Sharbat
    {"name": "Saffron Sharbat", "category": "drink", "subcategory": "Persian Sharbat", "price": 260},
    {"name": "Peppermint Sharbat", "category": "drink", "subcategory": "Persian Sharbat", "price": 210},
    # Milkshakes
    {"name": "Chocolate Shake", "category": "drink", "subcategory": "Milkshakes", "price": 330},
    {"name": "Lotus Shake", "category": "drink", "subcategory": "Milkshakes", "price": 340},
    {"name": "Vanilla Shake", "category": "drink", "subcategory": "Milkshakes", "price": 325},
    {"name": "Mango Shake", "category": "drink", "subcategory": "Milkshakes", "price": 350},
    {"name": "Power Shake", "category": "drink", "subcategory": "Milkshakes", "price": 340},
    {"name": "Pink Shake", "category": "drink", "subcategory": "Milkshakes", "price": 350},
    # Tea & Herbal Tea
    {"name": "Spring Tea", "category": "drink", "subcategory": "Tea & Herbal Tea", "price": 180},
    {"name": "Summer Tea", "category": "drink", "subcategory": "Tea & Herbal Tea", "price": 180},
    {"name": "Autumn Tea", "category": "drink", "subcategory": "Tea & Herbal Tea", "price": 180},
    {"name": "Winter Tea", "category": "drink", "subcategory": "Tea & Herbal Tea", "price": 180},
    {"name": "Brewed Tea", "category": "drink", "subcategory": "Tea & Herbal Tea", "price": 85},
    {"name": "Masala Tea", "category": "drink", "subcategory": "Tea & Herbal Tea", "price": 210},
    # Mocktails
    {"name": "Coconut Mojito", "category": "drink", "subcategory": "Mocktails", "price": 240},
    {"name": "Lemonade", "category": "drink", "subcategory": "Mocktails", "price": 195},
    {"name": "Mojito", "category": "drink", "subcategory": "Mocktails", "price": 210},
    {"name": "Pina Colada", "category": "drink", "subcategory": "Mocktails", "price": 230},
    # Soft Drinks (served with food)
    {"name": "Coca-Cola", "category": "drink", "subcategory": "Soft Drinks", "price": 150},
    {"name": "Sprite", "category": "drink", "subcategory": "Soft Drinks", "price": 150},
    {"name": "Fanta", "category": "drink", "subcategory": "Soft Drinks", "price": 150},
    {"name": "Water", "category": "drink", "subcategory": "Soft Drinks", "price": 80},
    # Desserts (served at bar)
    {"name": "Croissant", "category": "drink", "subcategory": "Desserts", "price": 230},
    {"name": "Chocolate Cookie Crinkle", "category": "drink", "subcategory": "Desserts", "price": 230},
    {"name": "Brownie", "category": "drink", "subcategory": "Desserts", "price": 230},
    {"name": "Brazilian Cake", "category": "drink", "subcategory": "Desserts", "price": 230},
    {"name": "Moist Chocolate Cake", "category": "drink", "subcategory": "Desserts", "price": 230},

    # --- Food ---
    # Salads
    {"name": "Fried Chicken Caesar", "category": "food", "subcategory": "Salads", "price": 760},
    {"name": "Grilled Chicken Caesar", "category": "food", "subcategory": "Salads", "price": 740},
    # Fried Items
    {"name": "Fried Fillet", "category": "food", "subcategory": "Fried Items", "price": 700},
    {"name": "Mini Strips", "category": "food", "subcategory": "Fried Items", "price": 660},
    {"name": "Fried Mushroom", "category": "food", "subcategory": "Fried Items", "price": 590},
    {"name": "Chicken Stroganoff", "category": "food", "subcategory": "Fried Items", "price": 980},
    {"name": "Beef Stroganoff", "category": "food", "subcategory": "Fried Items", "price": 980},
    {"name": "Chicken Steak", "category": "food", "subcategory": "Fried Items", "price": 1480},
    # Appetizers
    {"name": "Alfredo Cheese Fries", "category": "food", "subcategory": "Appetizers", "price": 480},
    {"name": "Bacon Cheese Fries", "category": "food", "subcategory": "Appetizers", "price": 490},
    {"name": "French Fries", "category": "food", "subcategory": "Appetizers", "price": 340},
    # Sandwiches
    {"name": "Pulled Beef Sandwich", "category": "food", "subcategory": "Sandwiches", "price": 860},
    {"name": "Chicken Pesto Sandwich", "category": "food", "subcategory": "Sandwiches", "price": 790},
    # Pasta
    {"name": "Fettuccine Beef Alfredo", "category": "food", "subcategory": "Pasta", "price": 890},
    {"name": "Fettuccine Chicken Marinara", "category": "food", "subcategory": "Pasta", "price": 630},
    {"name": "Fettuccine Chicken Pesto", "category": "food", "subcategory": "Pasta", "price": 690},
    {"name": "Penne Alfredo", "category": "food", "subcategory": "Pasta", "price": 580},
    # Burgers
    {"name": "Caramelized Burger", "category": "food", "subcategory": "Burgers", "price": 700},
    {"name": "Classic Burger", "category": "food", "subcategory": "Burgers", "price": 690},
    {"name": "Bacon Burger", "category": "food", "subcategory": "Burgers", "price": 690},
    {"name": "Zinger Burger", "category": "food", "subcategory": "Burgers", "price": 650},
    {"name": "Mushroom Burger", "category": "food", "subcategory": "Burgers", "price": 690},
    {"name": "Hot Burger", "category": "food", "subcategory": "Burgers", "price": 670},
    {"name": "Cheeseburger", "category": "food", "subcategory": "Burgers", "price": 680},
    # Pizza
    {"name": "Steak Pizza", "category": "food", "subcategory": "Pizza", "price": 870},
    {"name": "Bacon Pizza", "category": "food", "subcategory": "Pizza", "price": 620},
    {"name": "Garlic & Steak Pizza", "category": "food", "subcategory": "Pizza", "price": 890},
    {"name": "Margherita Pizza", "category": "food", "subcategory": "Pizza", "price": 300},
    {"name": "Meatball Pizza", "category": "food", "subcategory": "Pizza", "price": 880},
    {"name": "Garlic Bread", "category": "food", "subcategory": "Pizza", "price": 380},
    {"name": "Pulled Beef Pizza", "category": "food", "subcategory": "Pizza", "price": 880},
    {"name": "Pepperoni Pizza", "category": "food", "subcategory": "Pizza", "price": 620},
    {"name": "Chicken Pizza", "category": "food", "subcategory": "Pizza", "price": 690},
    {"name": "Chicken Pesto Pizza", "category": "food", "subcategory": "Pizza", "price": 780},
]


def seed():
    init_db()
    db = SessionLocal()

    # Seed PINs
    for role, pin in ROLE_PINS.items():
        existing = db.query(RolePin).filter(RolePin.role == role).first()
        if existing:
            existing.pin = pin
        else:
            db.add(RolePin(role=role, pin=pin))

    # Seed menu — add new items only, skip existing
    existing_names = {item.name for item in db.query(MenuItem.name).all()}
    added = 0
    for item in MENU_ITEMS:
        if item["name"] not in existing_names:
            db.add(MenuItem(**item))
            added += 1

    db.commit()
    db.close()
    print(f"Added {added} new menu items ({len(existing_names)} already existed). PINs updated.")


INVENTORY_ITEMS = [
    # Coffee & Tea
    {"name": "Espresso Beans", "category": "coffee", "unit": "kg", "quantity": 5, "min_quantity": 2, "cost_per_unit": 120000},
    {"name": "Decaf Beans", "category": "coffee", "unit": "kg", "quantity": 1, "min_quantity": 0.5, "cost_per_unit": 140000},
    {"name": "Matcha Powder", "category": "coffee", "unit": "packs", "quantity": 3, "min_quantity": 1, "cost_per_unit": 250000},
    {"name": "Chai Tea Mix", "category": "coffee", "unit": "packs", "quantity": 2, "min_quantity": 1, "cost_per_unit": 80000},
    {"name": "Brewed Tea Bags", "category": "coffee", "unit": "packs", "quantity": 4, "min_quantity": 2, "cost_per_unit": 45000},
    # Milk & Dairy
    {"name": "Fresh Milk", "category": "milk", "unit": "L", "quantity": 10, "min_quantity": 5, "cost_per_unit": 35000},
    {"name": "Oat Milk", "category": "milk", "unit": "L", "quantity": 6, "min_quantity": 3, "cost_per_unit": 65000},
    {"name": "Heavy Cream", "category": "milk", "unit": "L", "quantity": 3, "min_quantity": 1, "cost_per_unit": 55000},
    # Syrups & Flavors
    {"name": "Vanilla Syrup", "category": "syrups", "unit": "bottles", "quantity": 3, "min_quantity": 1, "cost_per_unit": 75000},
    {"name": "Caramel Syrup", "category": "syrups", "unit": "bottles", "quantity": 2, "min_quantity": 1, "cost_per_unit": 75000},
    {"name": "Chocolate Sauce", "category": "syrups", "unit": "bottles", "quantity": 3, "min_quantity": 1, "cost_per_unit": 60000},
    {"name": "Honey", "category": "syrups", "unit": "kg", "quantity": 2, "min_quantity": 0.5, "cost_per_unit": 90000},
    # Food Supplies
    {"name": "Chicken Breast", "category": "food_supplies", "unit": "kg", "quantity": 5, "min_quantity": 2, "cost_per_unit": 85000},
    {"name": "Beef Mince", "category": "food_supplies", "unit": "kg", "quantity": 3, "min_quantity": 1, "cost_per_unit": 120000},
    {"name": "Burger Buns", "category": "food_supplies", "unit": "pcs", "quantity": 30, "min_quantity": 10, "cost_per_unit": 5000},
    {"name": "Pasta (Fettuccine)", "category": "food_supplies", "unit": "kg", "quantity": 4, "min_quantity": 2, "cost_per_unit": 35000},
    {"name": "Penne Pasta", "category": "food_supplies", "unit": "kg", "quantity": 3, "min_quantity": 1, "cost_per_unit": 30000},
    {"name": "Pizza Dough", "category": "food_supplies", "unit": "pcs", "quantity": 15, "min_quantity": 5, "cost_per_unit": 15000},
    {"name": "Cheese (Mozzarella)", "category": "food_supplies", "unit": "kg", "quantity": 3, "min_quantity": 1, "cost_per_unit": 95000},
    {"name": "Bacon", "category": "food_supplies", "unit": "kg", "quantity": 2, "min_quantity": 0.5, "cost_per_unit": 130000},
    {"name": "Croissants (Frozen)", "category": "food_supplies", "unit": "pcs", "quantity": 20, "min_quantity": 10, "cost_per_unit": 12000},
    {"name": "Brownie Mix", "category": "food_supplies", "unit": "packs", "quantity": 5, "min_quantity": 2, "cost_per_unit": 45000},
    # Packaging
    {"name": "Coffee Cups (Hot)", "category": "packaging", "unit": "packs", "quantity": 10, "min_quantity": 3, "cost_per_unit": 35000},
    {"name": "Coffee Cups (Cold)", "category": "packaging", "unit": "packs", "quantity": 8, "min_quantity": 3, "cost_per_unit": 40000},
    {"name": "Paper Bags", "category": "packaging", "unit": "pcs", "quantity": 50, "min_quantity": 20, "cost_per_unit": 2000},
    {"name": "Straws", "category": "packaging", "unit": "packs", "quantity": 5, "min_quantity": 2, "cost_per_unit": 15000},
    # Cleaning
    {"name": "Dish Soap", "category": "cleaning", "unit": "bottles", "quantity": 3, "min_quantity": 1, "cost_per_unit": 25000},
    {"name": "Hand Soap", "category": "cleaning", "unit": "bottles", "quantity": 4, "min_quantity": 2, "cost_per_unit": 20000},
    {"name": "Sanitizer", "category": "cleaning", "unit": "bottles", "quantity": 3, "min_quantity": 1, "cost_per_unit": 30000},
    {"name": "Paper Towels", "category": "cleaning", "unit": "packs", "quantity": 6, "min_quantity": 2, "cost_per_unit": 35000},
]


def seed_inventory():
    init_db()
    db = SessionLocal()
    existing_names = {item.name for item in db.query(InventoryItem.name).all()}
    added = 0
    for item in INVENTORY_ITEMS:
        if item["name"] not in existing_names:
            db.add(InventoryItem(**item))
            added += 1
    db.commit()
    db.close()
    print(f"Added {added} inventory items ({len(existing_names)} already existed).")


if __name__ == "__main__":
    seed()
    seed_inventory()
