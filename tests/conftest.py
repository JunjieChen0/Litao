"""把 server/ 复制到临时目录后再导入，测试不会读到真实的 .env、数据库和上传目录，也不会真的发邮件。"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SANDBOX = Path(tempfile.mkdtemp(prefix="litao-test-"))

shutil.copytree(
    ROOT / "server", SANDBOX / "server", ignore=shutil.ignore_patterns("data", "uploads", "__pycache__")
)
(SANDBOX / "design").mkdir()
for _name in list(os.environ):
    if _name.startswith(("SMTP_", "APP_")) or _name in ("ADMIN_EMAILS", "ENABLE_DEV_ENDPOINTS", "SEED_DEMO_ITEMS"):
        del os.environ[_name]
sys.path.insert(0, str(SANDBOX))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server import config, db, main  # noqa: E402

assert Path(main.__file__).is_relative_to(SANDBOX)
assert not config.get_smtp_config()["enabled"]

PASSWORD = "test-pass-123"


def item_body(**fields) -> dict:
    return {
        "title": "二手教材", "price": 10, "category": "教材", "condition": "九成新",
        "description": "正常使用痕迹", "images": ["assets/items/001-1.jpg"], "trade": "面交", **fields,
    }


def pytest_unconfigure():
    shutil.rmtree(SANDBOX, ignore_errors=True)


@pytest.fixture(autouse=True)
def fresh_state():
    for path in config.DATA_DIR.glob("litao.db*"):
        path.unlink()
    for path in config.UPLOADS_DIR.iterdir():
        path.unlink()
    main._RATE_BUCKETS.clear()
    db.init_db()


@pytest.fixture
def conn():
    connection = db.get_conn()
    yield connection
    connection.close()


def check(res, status: int, code: str = "") -> None:
    """断言状态码；传了 code 时同时断言业务错误码。"""
    assert res.status_code == status, res.text
    if code:
        assert res.json()["code"] == code


class User:
    """一个已注册的用户，自带登录态。用 @njust.edu.cn 邮箱注册即为已认证。"""

    def __init__(self, email: str, name: str):
        self.email = email
        self.http = TestClient(main.app)
        code = self.ok("post", "/api/auth/send-register-code", json={"email": email})["devCode"]
        body = {"email": email, "code": code, "password": PASSWORD, "name": name}
        self.id = self.ok("post", "/api/auth/register", json=body)["user"]["id"]

    def call(self, method: str, url: str, **kwargs):
        return self.http.request(method, url, **kwargs)

    def ok(self, method: str, url: str, **kwargs) -> dict:
        res = self.call(method, url, **kwargs)
        assert res.status_code == 200, res.text
        return res.json()

    def fail(self, method: str, url: str, status: int, code: str = "", **kwargs) -> None:
        check(self.call(method, url, **kwargs), status, code)

    def sell(self, images=("assets/items/001-1.jpg",), title="二手教材", **fields) -> str:
        body = item_body(images=list(images), title=title, **fields)
        return self.ok("post", "/api/items", json=body)["item"]["id"]

    def order(self, item_id: str) -> str:
        return self.ok("post", "/api/orders", json={"itemId": item_id})["orderId"]

    def finish(self, order_id: str, action: str = "complete") -> None:
        self.ok("patch", f"/api/orders/{order_id}", json={"action": action})

    def review(self, order_id: str) -> None:
        self.ok("post", f"/api/orders/{order_id}/review", json={"rating": 5, "comment": "很准时"})

    def orders(self) -> list:
        return self.ok("get", "/api/orders")["orders"]

    def delete_account(self):
        return self.call("post", "/api/me/delete", json={"password": PASSWORD})


@pytest.fixture
def make_user():
    count = 0

    def make(name: str = "同学", verified: bool = True) -> User:
        nonlocal count
        count += 1
        return User(f"stu{count}@{'njust.edu.cn' if verified else 'qq.com'}", name)

    return make


@pytest.fixture
def make_admin(make_user, conn):
    def make() -> User:
        user = make_user("管理员")
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user.id,))
        conn.commit()
        return user

    return make


@pytest.fixture
def admin(make_admin):
    return make_admin()


@pytest.fixture
def guest():
    return TestClient(main.app)
