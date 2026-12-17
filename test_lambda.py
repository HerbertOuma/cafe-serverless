"""Local test: runs the handler against in-memory stand-ins for the two tables."""
import json
import lambda_function as app


class Menu:
    def scan(self):
        rows = json.load(open("menu-items.json"))["cafe-menu"]
        return {"Items": [{k: list(v.values())[0] for k, v in r["PutRequest"]["Item"].items()} for r in rows]}


class Orders:
    items = []

    def put_item(self, Item):
        self.items.append(Item)

    def query(self, Limit, **_):
        return {"Items": sorted(self.items, key=lambda o: o["sk"], reverse=True)[:Limit]}


app._tables = (Menu(), Orders())
get = {"requestContext": {"http": {"method": "GET"}}, "rawPath": "/"}


def post(body):
    return app.lambda_handler({"requestContext": {"http": {"method": "POST"}}, "rawPath": "/", "body": body}, None)


assert "Croissant" in app.lambda_handler(get, None)["body"]
reply = post("customer=Test+User&item_id=5&quantity=99")
assert reply["statusCode"] == 303 and reply["headers"]["Location"] == "/?thanks=Test%20User"
assert Orders.items[0]["item_name"] == "Coffee" and Orders.items[0]["quantity"] == 20
post("customer=&item_id=1")
post("customer=x&item_id=999")
assert len(Orders.items) == 1, "invalid orders must not be saved"
post("customer=%3Cscript%3E&item_id=1&quantity=abc")
page = app.lambda_handler(get, None)["body"]
assert "<script>" not in page and "&lt;script&gt;" in page
print("all tests passed")
