import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import PASSWORD
from server import config, main


def upload(user, endpoint="/api/upload") -> str:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buf, "PNG")
    return user.ok("post", endpoint, files={"file": ("a.png", buf.getvalue(), "image/png")})["url"]


def exists(url: str) -> bool:
    return (config.UPLOADS_DIR / url.split("/", 1)[1]).is_file()


# ---------- 限流 ----------

def login(client, email, ip=None):
    headers = {"X-Forwarded-For": ip} if ip else {}
    return client.post("/api/auth/login", json={"email": email, "password": "wrong-pass"}, headers=headers).status_code


def test_login_limit_ignores_forged_forwarded_for():
    client = TestClient(main.app)
    codes = [login(client, "a@qq.com", f"10.0.0.{i}") for i in range(11)]
    assert codes == [401] * 10 + [429]


def test_login_limit_per_ip_across_emails():
    client = TestClient(main.app)
    codes = [login(client, f"a{i}@qq.com") for i in range(61)]
    assert codes == [401] * 60 + [429]


def test_login_limit_does_not_affect_other_ip():
    client = TestClient(main.app)
    for _ in range(11):
        login(client, "a@qq.com")
    other = TestClient(main.app, client=("198.51.100.7", 5000))
    assert login(other, "a@qq.com") == 401


def test_send_code_limit_is_shared_by_all_endpoints(make_user):
    user = make_user()  # 注册用掉 1 次
    for i in range(28):
        user.ok("post", "/api/auth/send-register-code", json={"email": f"b{i}@qq.com"})
    user.ok("post", "/api/auth/send-reset-code", json={"email": user.email})
    for url, body in (
        ("/api/auth/send-register-code", {"email": "last@qq.com"}),
        ("/api/auth/send-reset-code", {"email": user.email}),
        ("/api/auth/edu/send-code", {"eduEmail": "other@njust.edu.cn"}),
    ):
        assert user.call("post", url, json=body).status_code == 429, url


# ---------- 图片删除 ----------

@pytest.mark.parametrize("variant", ["uploads/{}", "uploads/./{}", "uploads//{}"])
def test_deleting_account_keeps_image_used_by_other_item(make_user, variant):
    owner, attacker = make_user(), make_user()
    url = upload(owner)
    owner.sell([url])
    attacker.sell([variant.format(url.split("/")[1])])
    assert attacker.delete_account().status_code == 200
    assert exists(url)


def test_deleting_account_keeps_avatar_of_other_user(make_user):
    owner, attacker = make_user(), make_user()
    url = upload(owner, "/api/upload-avatar")
    for user in (owner, attacker):
        user.ok("patch", "/api/me", json={"avatarUrl": url})
    assert attacker.delete_account().status_code == 200
    assert exists(url)


def test_deleting_account_keeps_image_used_in_chat(make_user):
    seller, buyer, attacker = make_user(), make_user(), make_user()
    thread = buyer.ok("post", "/api/threads/inquiry", json={"itemId": seller.sell(), "text": "在吗"})["thread"]
    url = upload(buyer)
    buyer.ok("post", f"/api/threads/{thread['id']}/messages", json={"imageUrl": url})
    attacker.ok("patch", "/api/me", json={"avatarUrl": url})
    assert attacker.delete_account().status_code == 200
    assert exists(url)


def test_deleting_account_ignores_variant_path_of_unreferenced_file(make_user):
    owner, attacker = make_user(), make_user()
    url = upload(owner)  # 刚上传、还没发布
    attacker.ok("patch", "/api/me", json={"avatarUrl": f"uploads/./{url.split('/')[1]}"})
    assert attacker.delete_account().status_code == 200
    assert exists(url)


def test_deleting_account_removes_own_unreferenced_images(make_user):
    user = make_user()
    photo, avatar = upload(user), upload(user, "/api/upload-avatar")
    user.sell([photo])
    user.ok("patch", "/api/me", json={"avatarUrl": avatar})
    assert user.delete_account().status_code == 200
    assert not exists(photo) and not exists(avatar)


# ---------- 删除商品 ----------

@pytest.fixture
def sold(make_user):
    """一笔已完成且双方互评过的交易。"""
    seller, buyer = make_user("卖家"), make_user("买家")
    item_id = seller.sell()
    order_id = buyer.order(item_id)
    buyer.finish(order_id)
    buyer.review(order_id)
    seller.review(order_id)
    return seller, buyer, item_id, order_id


def test_delete_item_without_orders_is_permanent(make_user, conn):
    seller = make_user()
    item_id = seller.sell()
    seller.ok("delete", f"/api/items/{item_id}")
    assert conn.execute("SELECT COUNT(*) FROM items WHERE id = ?", (item_id,)).fetchone()[0] == 0


def test_delete_item_with_active_order_is_rejected(make_user):
    seller, buyer = make_user(), make_user()
    item_id = seller.sell()
    buyer.order(item_id)
    assert seller.call("delete", f"/api/items/{item_id}").status_code == 409
    assert len(buyer.orders()) == 1


def test_delete_sold_item_keeps_order_and_reviews(sold):
    seller, buyer, item_id, order_id = sold
    seller.ok("delete", f"/api/items/{item_id}")
    for user in (seller, buyer):
        assert [o["id"] for o in user.orders()] == [order_id]
    profile = buyer.ok("get", f"/api/users/{seller.id}")
    assert profile["user"]["soldCount"] == 1
    assert len(profile["reviews"]) == 1


def test_deleted_item_is_hidden_everywhere(sold, admin):
    seller, buyer, item_id, _ = sold
    buyer.ok("post", f"/api/favorites/{item_id}/toggle")
    seller.ok("delete", f"/api/items/{item_id}")

    assert seller.ok("get", "/api/me/items")["items"] == []
    assert seller.ok("get", "/api/me")["user"]["postCount"] == 0
    assert buyer.ok("get", "/api/favorites")["items"] == []
    assert buyer.ok("get", "/api/me")["user"]["favCount"] == 0
    chats = [t for t in buyer.ok("get", "/api/threads")["threads"] if not t["system"]]
    assert len(chats) == 1 and chats[0]["linkedItem"] is None
    assert item_id not in [i["id"] for i in admin.ok("get", "/api/admin/items")["items"]]

    for method, url, body in (
        ("get", f"/api/items/{item_id}", None),
        ("get", f"/api/items/{item_id}/comments", None),
        ("post", f"/api/items/{item_id}/comments", {"text": "还在吗"}),
        ("post", f"/api/favorites/{item_id}/toggle", None),
        ("post", "/api/threads/inquiry", {"itemId": item_id}),
        ("post", "/api/orders", {"itemId": item_id}),
        ("post", "/api/reports", {"targetType": "item", "targetId": item_id, "reason": "违规"}),
    ):
        assert buyer.call(method, url, json=body).status_code == 404, url


def test_deleted_item_cannot_be_revived(make_user, admin, conn):
    seller, buyer = make_user(), make_user()
    item_id = seller.sell()
    buyer.finish(buyer.order(item_id), "cancel")
    body = {"targetType": "item", "targetId": item_id, "reason": "违规"}
    report_id = buyer.ok("post", "/api/reports", json=body)["reportId"]
    seller.ok("delete", f"/api/items/{item_id}")

    assert seller.call("patch", f"/api/items/{item_id}/status", json={"status": "在售"}).status_code == 404
    assert admin.call("post", f"/api/admin/items/{item_id}/takedown", json={"status": "在售"}).status_code == 404
    admin.ok("post", f"/api/admin/reports/{report_id}/handle", json={"action": "takedown_item"})
    assert conn.execute("SELECT status FROM items WHERE id = ?", (item_id,)).fetchone()[0] == "已删除"


def test_purge_seed_keeps_orders(make_user, admin):
    buyer = make_user()
    buyer.finish(buyer.order("001"))
    active = buyer.order("002")
    result = admin.ok("post", "/api/admin/purge-seed")
    assert (result["deletedCount"], result["skippedCount"]) == (12, 1)
    assert admin.ok("get", "/api/admin/overview")["seedItemCount"] == 1
    assert len(buyer.orders()) == 2
    buyer.finish(active)


# ---------- 注销账号 ----------

@pytest.mark.parametrize("leaver", ["seller", "buyer"])
def test_account_with_orders_is_anonymized(sold, conn, leaver):
    seller, buyer, item_id, order_id = sold
    gone, other = (seller, buyer) if leaver == "seller" else (buyer, seller)
    gone.ok("patch", "/api/me", json={"bio": "电光院", "avatarUrl": upload(gone, "/api/upload-avatar")})
    assert gone.delete_account().status_code == 200

    orders = other.orders()
    assert [o["id"] for o in orders] == [order_id]
    assert orders[0]["partnerName"] == "已注销用户"
    reviews = other.ok("get", f"/api/users/{other.id}")["reviews"]
    assert [r["reviewerName"] for r in reviews] == ["已注销用户"]

    row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (gone.id,)).fetchone())
    assert row["deleted_at"] and not row["edu_verified"] and row["edu_email"] is None
    assert not (row["password_hash"] or row["avatar_url"] or row["bio"])
    assert gone.email not in str(row)
    for table, column in (("threads", "buyer_id"), ("threads", "seller_id"), ("favorites", "user_id")):
        assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} = ?", (gone.id,)).fetchone()[0] == 0
    assert list(config.UPLOADS_DIR.iterdir()) == []


def test_anonymized_account_cannot_log_in_but_email_is_reusable(sold, make_user):
    seller, *_ = sold
    old_cookies = dict(seller.http.cookies)
    seller.delete_account()

    stale = TestClient(main.app, cookies=old_cookies)
    assert stale.get("/api/me").json()["user"] is None
    body = {"email": seller.email, "password": PASSWORD}
    assert stale.post("/api/auth/login", json=body).status_code == 401

    again = type(seller)(seller.email, "新同学")
    assert again.id != seller.id
    assert again.orders() == []


def test_anonymized_account_is_hidden_from_admin(sold, admin):
    seller, buyer, *_ = sold
    seller.delete_account()
    assert seller.id not in [u["id"] for u in admin.ok("get", "/api/admin/users")["users"]]
    assert admin.ok("get", "/api/admin/overview")["userCount"] == 2
    assert admin.call("post", f"/api/admin/users/{seller.id}/ban", json={"banned": True}).status_code == 404


def test_account_without_orders_is_fully_deleted(make_user, conn):
    user = make_user()
    user.sell()
    assert user.delete_account().status_code == 200
    for table, column in (("users", "id"), ("items", "seller_id"), ("threads", "buyer_id")):
        assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} = ?", (user.id,)).fetchone()[0] == 0


def test_account_with_active_order_cannot_be_deleted(make_user):
    seller, buyer = make_user(), make_user()
    buyer.order(seller.sell())
    assert buyer.delete_account().status_code == 409
    assert seller.delete_account().status_code == 409
