"""聊天（C01–C09）。"""
import pytest


def unread(user, thread_id: str) -> int:
    threads = user.ok("get", "/api/threads")["threads"]
    return next(t["unread"] for t in threads if t["id"] == thread_id)


@pytest.fixture
def chat(make_user):
    """买家已发出一条咨询的会话，返回 (卖家, 买家, 会话 ID, 消息地址)。"""
    seller, buyer = make_user("卖家"), make_user("买家")
    res = buyer.ok("post", "/api/threads/inquiry", json={"itemId": seller.sell(), "text": "还在吗"})
    thread_id = res["thread"]["id"]
    return seller, buyer, thread_id, f"/api/threads/{thread_id}/messages"


def test_c01_inquiry_creates_unread(chat):
    seller, buyer, thread_id, _ = chat
    assert unread(seller, thread_id) == 1
    assert unread(buyer, thread_id) == 0


def test_c02_cannot_inquire_own_item(make_user):
    seller = make_user()
    seller.fail("post", "/api/threads/inquiry", 400, "SELF_ITEM", json={"itemId": seller.sell()})


def test_c03_stranger_cannot_access_thread(chat, make_user):
    _, _, thread_id, messages = chat
    stranger = make_user()
    stranger.fail("get", f"/api/threads/{thread_id}", 404, "THREAD_NOT_FOUND")
    stranger.fail("post", messages, 404, "THREAD_NOT_FOUND", json={"text": "你好"})


@pytest.mark.parametrize("text", ["", "   "])
def test_c04_empty_message(chat, text):
    chat[1].fail("post", chat[3], 400, "EMPTY_MESSAGE", json={"text": text})


@pytest.mark.parametrize("length, status", [(500, 200), (501, 422)])
def test_c05_message_length(chat, length, status):
    assert chat[1].call("post", chat[3], json={"text": "好" * length}).status_code == status


@pytest.mark.parametrize("url", ["https://example.com/a.jpg", "uploads/../server/main.py"])
def test_c06_invalid_image_path(chat, url):
    chat[1].fail("post", chat[3], 400, "INVALID_IMAGE", json={"imageUrl": url})


def test_c07_opening_thread_clears_unread(chat):
    seller, _, thread_id, _ = chat
    seller.ok("get", f"/api/threads/{thread_id}")
    assert unread(seller, thread_id) == 0


def test_c08_block_and_unblock(chat):
    seller, buyer, _, messages = chat
    seller.ok("post", f"/api/blocks/{buyer.id}/toggle")
    buyer.fail("post", messages, 403, "USER_BLOCKED", json={"text": "在吗"})
    seller.ok("post", f"/api/blocks/{buyer.id}/toggle")
    buyer.ok("post", messages, json={"text": "在吗"})


def test_c09_after_id_returns_only_newer(chat):
    seller, buyer, thread_id, messages = chat
    last_id = buyer.ok("get", f"/api/threads/{thread_id}")["thread"]["lastId"]
    seller.ok("post", messages, json={"text": "还在"})
    logs = buyer.ok("get", f"/api/threads/{thread_id}", params={"afterId": last_id})["thread"]["logs"]
    assert [(m["text"], m["dir"]) for m in logs] == [("还在", "in")]
