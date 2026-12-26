"""订单（O01–O20）与评价（R01–R07）。"""
import pytest

from conftest import check
from server import main


def item_status(user, item_id: str) -> str:
    return user.ok("get", f"/api/items/{item_id}")["item"]["status"]


def order_status(user) -> str:
    return user.orders()[0]["status"]


@pytest.fixture
def pending(make_user):
    """一笔待面交订单。"""
    seller, buyer = make_user("卖家"), make_user("买家")
    item_id = seller.sell()
    return seller, buyer, item_id, buyer.order(item_id)


@pytest.fixture
def done(pending):
    """一笔已完成、尚未评价的订单。"""
    seller, buyer, _, order_id = pending
    buyer.finish(order_id)
    return seller, buyer, order_id


# ---------- 订单 ----------

def test_o01_buyer_orders_item(pending):
    _, buyer, item_id, _ = pending
    assert order_status(buyer) == "待面交"
    assert item_status(buyer, item_id) == "已预订"


def test_o02_cannot_order_own_item(make_user):
    seller = make_user()
    seller.fail("post", "/api/orders", 400, "SELF_ORDER", json={"itemId": seller.sell()})


def test_o03_reserved_item_cannot_be_ordered_again(pending, make_user):
    make_user().fail("post", "/api/orders", 409, "ITEM_UNAVAILABLE", json={"itemId": pending[2]})


def test_o04_order_missing_item(make_user):
    make_user().fail("post", "/api/orders", 404, "ITEM_NOT_FOUND", json={"itemId": "i_missing"})


def test_o05_unverified_user_cannot_order(make_user):
    item_id = make_user().sell()
    make_user(verified=False).fail("post", "/api/orders", 403, "EDU_EMAIL_REQUIRED", json={"itemId": item_id})


def test_o06_buyer_completes_order(pending):
    _, buyer, item_id, order_id = pending
    buyer.finish(order_id)
    assert order_status(buyer) == "已完成"
    assert item_status(buyer, item_id) == "已售出"


def test_o07_seller_cannot_complete_order(pending):
    seller, buyer, _, order_id = pending
    seller.fail("patch", f"/api/orders/{order_id}", 403, "BUYER_ONLY_COMPLETE", json={"action": "complete"})
    assert order_status(buyer) == "待面交"


@pytest.mark.parametrize("canceller", [0, 1], ids=["seller", "buyer"])
def test_o08_cancel_puts_item_back_on_sale(pending, make_user, canceller):
    _, buyer, item_id, order_id = pending
    pending[canceller].finish(order_id, "cancel")
    assert order_status(buyer) == "已取消"
    assert item_status(buyer, item_id) == "在售"
    make_user().order(item_id)


@pytest.mark.parametrize("first, second", [("complete", "cancel"), ("cancel", "complete")])
def test_o09_closed_order_cannot_change(pending, first, second):
    _, buyer, _, order_id = pending
    buyer.finish(order_id, first)
    buyer.fail("patch", f"/api/orders/{order_id}", 400, "ORDER_CLOSED", json={"action": second})


@pytest.mark.parametrize("action", ["complete", "cancel"])
def test_o10_stranger_cannot_touch_order(pending, make_user, action):
    _, buyer, _, order_id = pending
    make_user().fail("patch", f"/api/orders/{order_id}", 404, "ORDER_NOT_FOUND", json={"action": action})
    assert order_status(buyer) == "待面交"


def test_o11_unknown_action(pending):
    _, buyer, _, order_id = pending
    buyer.fail("patch", f"/api/orders/{order_id}", 400, "INVALID_ACTION", json={"action": "refund"})
    assert order_status(buyer) == "待面交"


@pytest.mark.parametrize("seller_blocks", [True, False])
def test_o12_blocked_pair_cannot_trade(make_user, seller_blocks):
    seller, buyer = make_user(), make_user()
    item_id = seller.sell()
    blocker, blocked = (seller, buyer) if seller_blocks else (buyer, seller)
    blocker.ok("post", f"/api/blocks/{blocked.id}/toggle")
    buyer.fail("post", "/api/orders", 403, "USER_BLOCKED", json={"itemId": item_id})


# ---------- 下单接口的基本路径 ----------

@pytest.fixture
def listing(make_user):
    """江阴校区卖家的一件在售商品，和一个已认证的买家。"""
    seller, buyer = make_user("卖家"), make_user("买家")
    seller.ok("patch", "/api/me", json={"campus": "江阴校区"})
    return seller, buyer, seller.sell()


def placed(buyer, **fields) -> tuple:
    """下单，返回订单里记录的（校区，备注）。"""
    buyer.ok("post", "/api/orders", json=fields)
    order = buyer.orders()[0]
    return order["campus"], order["meetupNote"]


def test_o13_order_with_campus_and_note(listing):
    _, buyer, item_id = listing
    fields = {"campus": "盱眙基地", "meetupNote": "周三中午二食堂门口"}
    assert placed(buyer, itemId=item_id, **fields) == ("盱眙基地", "周三中午二食堂门口")
    assert item_status(buyer, item_id) == "已预订"


def test_o14_guest_cannot_order(listing, guest):
    check(guest.post("/api/orders", json={"itemId": listing[2]}), 401, "AUTH_REQUIRED")


def test_o15_banned_user_cannot_order(listing, conn):
    # 后台封禁会让旧登录失效（只会得到 401），这里直接改库以保留登录态。
    _, buyer, item_id = listing
    conn.execute("UPDATE users SET is_banned = 1 WHERE id = ?", (buyer.id,))
    conn.commit()
    buyer.fail("post", "/api/orders", 403, "ACCOUNT_BANNED", json={"itemId": item_id})


def test_o16_item_id_is_required(listing):
    listing[1].fail("post", "/api/orders", 422, json={})


def test_o17_invalid_campus_uses_seller_campus(listing):
    _, buyer, item_id = listing
    campus, _ = placed(buyer, itemId=item_id, campus="火星校区", meetupNote="图书馆门口")
    assert campus == "江阴校区"


def test_o18_empty_note_uses_default(listing):
    _, buyer, item_id = listing
    _, note = placed(buyer, itemId=item_id, campus="盱眙基地", meetupNote="")
    assert note == "校内当面验货交接（盱眙基地）"


def test_o19_note_with_banned_word(listing):
    _, buyer, item_id = listing
    body = {"itemId": item_id, "meetupNote": "顺便代考"}
    buyer.fail("post", "/api/orders", 400, "CONTENT_MODERATION", json=body)
    assert buyer.orders() == []
    assert item_status(buyer, item_id) == "在售"


def test_o20_item_taken_after_status_check(listing, conn, monkeypatch):
    _, buyer, item_id = listing
    check_note = main._assert_clean_content

    def reserve_then_check(*texts):
        # 备注检查排在“商品在售”判断之后、锁定商品之前，在这里模拟别人抢先预订。
        conn.execute("UPDATE items SET status = '已预订' WHERE id = ?", (item_id,))
        conn.commit()
        check_note(*texts)

    monkeypatch.setattr(main, "_assert_clean_content", reserve_then_check)
    buyer.fail("post", "/api/orders", 409, "ITEM_UNAVAILABLE", json={"itemId": item_id})
    assert buyer.orders() == []


# ---------- 评价 ----------

def test_r01_cannot_review_pending_order(pending):
    _, buyer, _, order_id = pending
    buyer.fail("post", f"/api/orders/{order_id}/review", 400, "ORDER_NOT_COMPLETED", json={"rating": 5})


@pytest.mark.parametrize("rating, status", [(1, 200), (5, 200), (0, 422), (6, 422)])
def test_r02_r03_rating_bounds(done, rating, status):
    _, buyer, order_id = done
    assert buyer.call("post", f"/api/orders/{order_id}/review", json={"rating": rating}).status_code == status


def test_r04_cannot_review_twice(done):
    _, buyer, order_id = done
    buyer.review(order_id)
    buyer.fail("post", f"/api/orders/{order_id}/review", 409, "ALREADY_REVIEWED", json={"rating": 4})


def test_r05_stranger_cannot_review(done, make_user):
    make_user().fail("post", f"/api/orders/{done[2]}/review", 404, "ORDER_NOT_FOUND", json={"rating": 5})


def test_r06_reviews_update_seller_profile(make_user):
    seller = make_user()
    for rating in (5, 2):
        buyer = make_user()
        order_id = buyer.order(seller.sell())
        buyer.finish(order_id)
        buyer.ok("post", f"/api/orders/{order_id}/review", json={"rating": rating})
    profile = buyer.ok("get", f"/api/users/{seller.id}")["user"]
    assert (profile["reviewCount"], profile["ratingAvg"]) == (2, 3.5)


@pytest.mark.parametrize("length, status", [(200, 200), (201, 422)])
def test_r07_comment_length(done, length, status):
    _, buyer, order_id = done
    body = {"rating": 5, "comment": "好" * length}
    assert buyer.call("post", f"/api/orders/{order_id}/review", json=body).status_code == status
