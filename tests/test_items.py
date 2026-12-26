"""发布与搜索（I01–I15）。系统自带示例商品，搜索用独特关键词 KEY 避免干扰。"""
import pytest

from conftest import check, item_body

KEY = "量子蓝鲸"
IMG = "assets/items/001-1.jpg"


def search(user, **params) -> dict:
    return user.ok("get", "/api/items", params=params)


def publish(user, **fields):
    return user.call("post", "/api/items", json=item_body(**fields))


def test_i01_publish_item(make_user):
    seller = make_user()
    item_id = seller.sell(title=f"{KEY}教材")
    result = search(seller, q=KEY)
    assert [(i["id"], i["status"]) for i in result["items"]] == [(item_id, "在售")]


@pytest.mark.parametrize(
    "title, status, code",
    [("", 422, ""), ("书", 200, ""), ("书" * 60, 200, ""), ("书" * 61, 422, ""), ("   ", 400, "INVALID_FORM")],
    ids=["0", "1", "60", "61", "blank"],
)
def test_i02_title_length(make_user, title, status, code):
    check(publish(make_user(), title=title), status, code)


@pytest.mark.parametrize("price, status", [(-0.01, 422), (0, 200), (99999, 200), (99999.01, 422)])
def test_i03_price_bounds(make_user, price, status):
    check(publish(make_user(), price=price), status)


@pytest.mark.parametrize("count, status", [(0, 422), (1, 200), (6, 200), (7, 422)])
def test_i04_image_count(make_user, count, status):
    check(publish(make_user(), images=[IMG] * count), status)


@pytest.mark.parametrize("length, status", [(500, 200), (501, 422)])
def test_i05_description_length(make_user, length, status):
    check(publish(make_user(), description="好" * length), status)


def test_i06_unknown_category(make_user):
    check(publish(make_user(), category="军火"), 400, "INVALID_CATEGORY")


@pytest.mark.parametrize("title", ["考研答案", "考·研 答-案"])
def test_i07_prohibited_title(make_user, title):
    check(publish(make_user(), title=title), 400, "CONTENT_MODERATION")


def test_i08_unverified_user_cannot_publish(make_user):
    check(publish(make_user(verified=False)), 403, "EDU_EMAIL_REQUIRED")


def test_i09_cannot_edit_others_item(make_user):
    item_id = make_user().sell()
    make_user().fail("patch", f"/api/items/{item_id}", 403, "FORBIDDEN", json=item_body(title="改掉"))


def test_i10_reserved_item_cannot_be_edited(make_user):
    seller = make_user()
    item_id = seller.sell()
    make_user().order(item_id)
    seller.fail("patch", f"/api/items/{item_id}", 400, "ORDER_ACTIVE", json=item_body(price=1))
    seller.fail("patch", f"/api/items/{item_id}/status", 400, "ORDER_ACTIVE", json={"status": "已下架"})


def test_i11_takedown_and_relist(make_user):
    seller = make_user()
    item_id = seller.sell(title=KEY)
    for status, total in (("已下架", 0), ("在售", 1)):
        seller.ok("patch", f"/api/items/{item_id}/status", json={"status": status})
        assert search(seller, q=KEY)["total"] == total


def test_i12_search_fields(make_user):
    by_title, by_desc, by_name = make_user(), make_user(), make_user("青石板桥")
    expected = {
        KEY: by_title.sell(title=f"九成新{KEY}"),
        "琥珀风铃": by_desc.sell(description="附赠琥珀风铃一个"),
        "青石板桥": by_name.sell(),
    }
    for keyword, item_id in expected.items():
        assert [i["id"] for i in search(by_title, q=keyword)["items"]] == [item_id], keyword
    assert search(by_title, q="不存在的词")["total"] == 0


def test_i13_filter_and_sort(make_user):
    seller, away = make_user(), make_user()
    away.ok("patch", "/api/me", json={"campus": "江阴校区"})
    cheap, mid = (seller.sell(title=KEY, price=p, category="电子") for p in (5, 50))
    seller.sell(title=KEY, price=500, category="电子")  # 超过最高价
    seller.sell(title=KEY, price=6, category="教材")  # 分类不符
    away.sell(title=KEY, price=7, category="电子")  # 校区不符
    result = search(seller, q=KEY, cat="电子", campus="南京校区", maxPrice=50, sort="价格")
    assert [i["id"] for i in result["items"]] == [cheap, mid]


def test_i14_pagination(make_user):
    seller = make_user()
    ids = {seller.sell(title=KEY) for _ in range(3)}
    first, second = (search(seller, q=KEY, page=p, limit=2) for p in (1, 2))
    assert (len(first["items"]), first["hasMore"], first["total"]) == (2, True, 3)
    assert (len(second["items"]), second["hasMore"]) == (1, False)
    assert {i["id"] for i in first["items"] + second["items"]} == ids


def test_i15_blocked_seller_is_hidden(make_user):
    seller, buyer = make_user(), make_user()
    seller.sell(title=KEY)
    assert search(buyer, q=KEY)["total"] == 1
    buyer.ok("post", f"/api/blocks/{seller.id}/toggle")
    assert search(buyer, q=KEY)["total"] == 0


@pytest.mark.parametrize("keyword", ["%", "_"])
def test_q3_search_wildcards_are_literal(make_user, keyword):
    seller = make_user()
    item_id = seller.sell(title=f"特价{keyword}清仓")
    items = search(seller, q=keyword)["items"]
    assert item_id in [i["id"] for i in items]
    assert all(keyword in i["title"] + i["description"] for i in items)  # 示例商品的描述里也有 97%
