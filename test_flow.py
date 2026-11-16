import urllib.request
import json

# Test order creation
order_data = json.dumps({
    "table_number": "آنلاین",
    "notes": "Test order - 09121234567",
    "items": [{"menu_item_id": 104, "quantity": 1}]
}).encode('utf-8')

print("Creating order...")
req = urllib.request.Request("http://localhost:8000/api/orders", data=order_data, headers={"Content-Type": "application/json"})
try:
    resp = urllib.request.urlopen(req)
    result = json.loads(resp.read().decode())
    print(f"Response: {result}")
    order_id = result["id"]
    print(f"Order created with ID: {order_id}")

    # Test payment submission
    payment_data = json.dumps({
        "card_number": "1234",
        "payment_proof": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    }).encode('utf-8')

    print("\nSubmitting payment...")
    req2 = urllib.request.Request(f"http://localhost:8000/api/orders/{order_id}/submit-payment", data=payment_data, headers={"Content-Type": "application/json"})
    resp2 = urllib.request.urlopen(req2)
    result2 = json.loads(resp2.read().decode())
    print(f"Response: {result2}")

except Exception as e:
    print(f"Error: {e}")
