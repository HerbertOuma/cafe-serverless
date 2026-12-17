"""Cafe app on Lambda: API Gateway (HTTP API) -> this function -> DynamoDB."""
import base64
import html
import os
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, quote

MENU_TABLE = os.environ.get("MENU_TABLE", "cafe-menu")
ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "cafe-orders")
_tables = None


def tables():
    """Create the DynamoDB handles once per execution environment."""
    global _tables
    if _tables is None:
        import boto3
        db = boto3.resource("dynamodb")
        _tables = (db.Table(MENU_TABLE), db.Table(ORDERS_TABLE))
    return _tables


def h(value):
    return html.escape(str(value), quote=True)


def read_menu(table):
    return sorted(table.scan()["Items"], key=lambda item: int(item["id"]))


def recent_orders(table):
    return table.query(
        KeyConditionExpression="pk = :p",
        ExpressionAttributeValues={":p": "ORDER"},
        ScanIndexForward=False,  # newest first
        Limit=10,
    )["Items"]


def place_order(event, menu, table):
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8", "replace")
    form = {key: values[0] for key, values in parse_qs(body).items()}

    customer = form.get("customer", "").strip()[:60]
    item = next((m for m in menu if str(m["id"]) == form.get("item_id")), None)
    try:
        quantity = max(1, min(20, int(form.get("quantity", 1))))
    except ValueError:
        quantity = 1
    if not customer or item is None:
        return None

    now = datetime.now(timezone.utc)
    table.put_item(Item={
        "pk": "ORDER",
        "sk": f"{now.isoformat()}#{uuid.uuid4().hex[:8]}",
        "customer": customer,
        "item_name": item["name"],
        "quantity": quantity,
        "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
    })
    return customer


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Café – Serverless Edition</title>
<style>
body {{ font-family: Georgia, serif; background: #faf6f0; color: #3b2a1a; margin: 0; }}
header {{ background: #6b3e26; color: #fff; padding: 24px 16px; text-align: center; }}
main {{ max-width: 860px; margin: 0 auto; padding: 16px; }}
table {{ width: 100%; border-collapse: collapse; margin: 12px 0 24px; }}
th, td {{ padding: 8px; border-bottom: 1px solid #e3d5c3; text-align: left; }}
form {{ background: #fff; padding: 16px; border: 1px solid #e3d5c3; border-radius: 8px; }}
input, select, button {{ font: inherit; padding: 6px; margin: 4px 0 12px; }}
button {{ background: #6b3e26; color: #fff; border: 0; border-radius: 4px; padding: 8px 16px; cursor: pointer; }}
.ok {{ background: #e2f3e2; padding: 8px; }}
footer {{ font-size: 0.85em; color: #7a6450; text-align: center; padding: 16px; }}
</style></head><body>
<header><h1>The Café</h1><p>Fresh pastries &amp; coffee</p></header>
<main>
{notice}
<h2>Menu</h2>
<table><tr><th>Item</th><th>Description</th><th>Price</th></tr>{menu_rows}</table>
<h2>Place an order</h2>
<form method="post">
<label>Your name<br><input name="customer" maxlength="60" required></label><br>
<label>Item<br><select name="item_id">{options}</select></label><br>
<label>Quantity<br><input type="number" name="quantity" value="1" min="1" max="20"></label><br>
<button type="submit">Order</button>
</form>
<h2>Recent orders</h2>
<table><tr><th>Customer</th><th>Item</th><th>Qty</th><th>Time (UTC)</th></tr>{order_rows}</table>
</main>
<footer>Served by AWS Lambda ({function}) · Data in Amazon DynamoDB</footer>
</body></html>"""


def render(menu, orders, thanks):
    return PAGE.format(
        notice=f'<p class="ok">Thanks, {h(thanks)}! Your order was saved.</p>' if thanks else "",
        menu_rows="".join(
            f"<tr><td>{h(m['name'])}</td><td>{h(m['description'])}</td><td>${h(m['price'])}</td></tr>"
            for m in menu),
        options="".join(f'<option value="{h(m["id"])}">{h(m["name"])}</option>' for m in menu),
        order_rows="".join(
            f"<tr><td>{h(o['customer'])}</td><td>{h(o['item_name'])}</td>"
            f"<td>{h(o['quantity'])}</td><td>{h(o['created_at'])}</td></tr>"
            for o in orders),
        function=h(os.environ.get("AWS_LAMBDA_FUNCTION_NAME", "local")),
    )


def lambda_handler(event, context):
    menu_table, orders_table = tables()
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    menu = read_menu(menu_table)

    if method == "POST":
        customer = place_order(event, menu, orders_table)
        # Redirect after saving so refreshing the page does not order twice.
        location = event.get("rawPath", "/")
        if customer:
            location += "?thanks=" + quote(customer)
        return {"statusCode": 303, "headers": {"Location": location}, "body": ""}

    thanks = (event.get("queryStringParameters") or {}).get("thanks", "")[:60]
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "text/html; charset=utf-8"},
        "body": render(menu, recent_orders(orders_table), thanks),
    }
