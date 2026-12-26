"""举报与管理后台（M01–M10）。"""
import pytest

from conftest import PASSWORD, check, item_body

KEY = "量子蓝鲸"


def report(user, target_type: str, target_id: str) -> str:
    body = {"targetType": target_type, "targetId": target_id, "reason": "疑似违规"}
    return user.ok("post", "/api/reports", json=body)["reportId"]


def handle(admin, report_id: str, action: str):
    return admin.call("post", f"/api/admin/reports/{report_id}/handle", json={"action": action})


def ban(admin, user_id: str, banned: bool = True):
    return admin.call("post", f"/api/admin/users/{user_id}/ban", json={"banned": banned})


def login(guest, user):
    return guest.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})


def report_status(admin, report_id: str) -> str:
    reports = admin.ok("get", "/api/admin/reports", params={"status": "全部"})["reports"]
    return next(r["status"] for r in reports if r["id"] == report_id)


def item_status(user, item_id: str) -> str:
    return user.ok("get", f"/api/items/{item_id}")["item"]["status"]


@pytest.mark.parametrize(
    "method, url, body",
    [
        ("get", "/api/admin/overview", None),
        ("get", "/api/admin/reports", None),
        ("post", "/api/admin/reports/x/handle", {"action": "dismiss"}),
        ("get", "/api/admin/users", None),
        ("post", "/api/admin/users/x/ban", {"banned": True}),
        ("get", "/api/admin/items", None),
        ("post", "/api/admin/items/001/takedown", {"status": "已下架"}),
        ("post", "/api/admin/purge-seed", None),
    ],
)
def test_m01_admin_endpoints_need_admin(guest, make_user, method, url, body):
    make_user().fail(method, url, 403, "ADMIN_REQUIRED", json=body)
    check(guest.request(method, url, json=body), 401, "AUTH_REQUIRED")


def test_m02_report_shows_up_as_pending(make_user, admin):
    report_id = report(make_user(), "item", make_user().sell())
    pending = admin.ok("get", "/api/admin/reports")["reports"]
    assert [(r["id"], r["status"]) for r in pending] == [(report_id, "待处理")]


@pytest.mark.parametrize(
    "target_type, status, code", [("item", 404, "TARGET_NOT_FOUND"), ("order", 400, "INVALID_TARGET")]
)
def test_m03_invalid_report_target(make_user, target_type, status, code):
    body = {"targetType": target_type, "targetId": "missing", "reason": "疑似违规"}
    make_user().fail("post", "/api/reports", status, code, json=body)


def test_m04_dismiss_report(make_user, admin):
    item_id = make_user().sell()
    report_id = report(make_user(), "item", item_id)
    check(handle(admin, report_id, "dismiss"), 200)
    assert report_status(admin, report_id) == "已驳回"
    assert item_status(admin, item_id) == "在售"


def test_m05_takedown_reported_item(make_user, admin):
    item_id = make_user().sell(title=KEY)
    report_id = report(make_user(), "item", item_id)
    check(handle(admin, report_id, "takedown_item"), 200)
    assert report_status(admin, report_id) == "已下架商品"
    assert item_status(admin, item_id) == "已下架"
    assert admin.ok("get", "/api/items", params={"q": KEY})["total"] == 0


def test_m06_m07_ban_and_unban(make_user, admin, guest):
    user = make_user()
    item_id = user.sell()
    check(ban(admin, user.id), 200)
    user.fail("get", "/api/orders", 401, "AUTH_REQUIRED")
    check(login(guest, user), 403, "ACCOUNT_BANNED")
    assert item_status(admin, item_id) == "已下架"

    check(ban(admin, user.id, banned=False), 200)
    check(login(guest, user), 200)


def test_m08_cannot_ban_admins(admin, make_admin):
    check(ban(admin, admin.id), 400, "SELF_ACTION")
    check(ban(admin, make_admin().id), 400, "ADMIN_PROTECTED")


def test_m09_report_rate_limit(make_user):
    user, item_id = make_user(), make_user().sell()
    for _ in range(10):
        report(user, "item", item_id)
    body = {"targetType": "item", "targetId": item_id, "reason": "疑似违规"}
    user.fail("post", "/api/reports", 429, "RATE_LIMITED", json=body)


def test_m10_cannot_takedown_item_from_user_report(make_user, admin):
    report_id = report(make_user(), "user", make_user().id)
    check(handle(admin, report_id, "takedown_item"), 400, "INVALID_ACTION")
    assert report_status(admin, report_id) == "待处理"


# ---------- 修复过的问题 ----------

def takedown(admin, item_id: str, status: str):
    return admin.call("post", f"/api/admin/items/{item_id}/takedown", json={"status": status})


@pytest.mark.parametrize("completed", [False, True], ids=["pending", "sold"])
@pytest.mark.parametrize("by_admin", [True, False], ids=["admin", "seller"])
def test_q1_item_with_order_cannot_be_relisted(make_user, admin, completed, by_admin):
    seller, buyer = make_user(), make_user()
    item_id = seller.sell()
    order_id = buyer.order(item_id)
    if completed:
        buyer.finish(order_id)
    if by_admin:
        res = takedown(admin, item_id, "在售")
    else:  # 管理员下架后，卖家自己重新上架
        check(takedown(admin, item_id, "已下架"), 200)
        res = seller.call("patch", f"/api/items/{item_id}/status", json={"status": "在售"})
    check(res, 400, "ORDER_ACTIVE")
    make_user().fail("post", "/api/orders", 409, "ITEM_UNAVAILABLE", json={"itemId": item_id})


def test_q1_item_can_be_relisted_after_cancel(make_user, admin):
    buyer, item_id = make_user(), make_user().sell()
    order_id = buyer.order(item_id)
    check(takedown(admin, item_id, "已下架"), 200)
    buyer.finish(order_id, "cancel")
    assert item_status(admin, item_id) == "已下架"
    check(takedown(admin, item_id, "在售"), 200)
    make_user().order(item_id)


def test_q2_handled_report_cannot_be_handled_again(make_user, admin):
    item_id = make_user().sell()
    report_id = report(make_user(), "item", item_id)
    check(handle(admin, report_id, "dismiss"), 200)
    check(handle(admin, report_id, "takedown_item"), 400, "REPORT_CLOSED")
    assert report_status(admin, report_id) == "已驳回"
    assert item_status(admin, item_id) == "在售"


@pytest.mark.parametrize("keyword", ["%", "_"])
def test_q3_admin_search_wildcards_are_literal(make_user, admin, keyword):
    seller = make_user(f"甲{keyword}乙")
    item_id = seller.sell(title="普通商品")
    users = admin.ok("get", "/api/admin/users", params={"q": keyword})["users"]
    items = admin.ok("get", "/api/admin/items", params={"q": keyword})["items"]
    assert [u["id"] for u in users] == [seller.id]
    assert [i["id"] for i in items] == [item_id]


# ---------- 管理员下架的商品只有管理员能恢复 ----------

@pytest.mark.parametrize("by_report", [True, False], ids=["report", "direct"])
def test_seller_cannot_relist_item_taken_down_by_admin(make_user, admin, by_report):
    seller = make_user()
    item_id = seller.sell()
    if by_report:
        check(handle(admin, report(make_user(), "item", item_id), "takedown_item"), 200)
    else:
        check(takedown(admin, item_id, "已下架"), 200)
    seller.ok("patch", f"/api/items/{item_id}/status", json={"status": "已下架"})  # 卖家再点一次下架不会清除限制
    seller.ok("patch", f"/api/items/{item_id}", json=item_body(title="改个标题"))  # 编辑也不会

    seller.fail("patch", f"/api/items/{item_id}/status", 403, "ADMIN_TAKEDOWN", json={"status": "在售"})

    assert item_status(admin, item_id) == "已下架"
    assert seller.ok("get", "/api/me/items")["items"][0]["adminTakedown"] is True


def test_seller_can_manage_item_again_after_admin_restores(make_user, admin):
    seller = make_user()
    item_id = seller.sell()
    check(takedown(admin, item_id, "已下架"), 200)
    check(takedown(admin, item_id, "在售"), 200)
    for status in ("已下架", "在售"):
        seller.ok("patch", f"/api/items/{item_id}/status", json={"status": status})
        assert item_status(admin, item_id) == status
