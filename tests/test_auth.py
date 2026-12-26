"""注册与登录（A01–A12）。"""
import pytest
from fastapi.testclient import TestClient

from conftest import PASSWORD, check
from server import main

NEW_PASSWORD = "new-pass-456"


def send_code(client, email: str) -> str:
    res = client.post("/api/auth/send-register-code", json={"email": email})
    check(res, 200)
    return res.json()["devCode"]


def register(client, email="new@qq.com", **fields):
    body = {"email": email, "code": send_code(client, email), "password": PASSWORD, "name": "新同学", **fields}
    return client.post("/api/auth/register", json=body)


def login(client, email: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.mark.parametrize("email, verified", [("new@njust.edu.cn", True), ("new@qq.com", False)])
def test_a01_a02_register_logs_in(guest, email, verified):
    check(register(guest, email), 200)
    me = guest.get("/api/me").json()["user"]
    assert (me["email"], me["eduVerified"]) == (email, verified)


@pytest.mark.parametrize("length, status", [(5, 422), (6, 200), (64, 200), (65, 422)])
def test_a03_password_length(guest, length, status):
    check(register(guest, password="a" * length), status)


@pytest.mark.parametrize(
    "name, status, code",
    [("", 422, ""), ("甲", 200, ""), ("甲" * 20, 200, ""), ("甲" * 21, 422, ""), ("   ", 400, "INVALID_NAME")],
    ids=["0", "1", "20", "21", "blank"],
)
def test_a04_name_length(guest, name, status, code):
    check(register(guest, name=name), status, code)


def test_a05_wrong_code(guest):
    right = send_code(guest, "new@qq.com")
    body = {"email": "new@qq.com", "code": f"{(int(right) + 1) % 1000000:06d}", "password": PASSWORD, "name": "新同学"}
    check(guest.post("/api/auth/register", json=body), 400, "INVALID_CODE")


def test_a06_email_already_registered(guest, make_user):
    email = make_user().email
    check(guest.post("/api/auth/send-register-code", json={"email": email}), 409, "EMAIL_TAKEN")
    body = {"email": email, "code": "123456", "password": PASSWORD, "name": "新同学"}
    check(guest.post("/api/auth/register", json=body), 409, "EMAIL_TAKEN")


def test_a07_login_failure_does_not_reveal_account(guest, make_user):
    wrong_password = login(guest, make_user().email, "wrong-pass")
    unknown_email = login(guest, "nobody@qq.com")
    check(wrong_password, 401, "INVALID_CREDENTIALS")
    check(unknown_email, 401, "INVALID_CREDENTIALS")
    assert wrong_password.json() == unknown_email.json()


def test_a08_change_password_logs_out_other_device(make_user):
    user = make_user()
    other = TestClient(main.app)
    check(login(other, user.email), 200)
    check(other.get("/api/orders"), 200)

    user.ok("post", "/api/auth/change-password", json={"oldPassword": PASSWORD, "newPassword": NEW_PASSWORD})

    user.ok("get", "/api/orders")
    check(other.get("/api/orders"), 401, "AUTH_REQUIRED")


def test_a09_reset_password(guest, make_user):
    email = make_user().email
    code = guest.post("/api/auth/send-reset-code", json={"email": email}).json()["devCode"]
    body = {"email": email, "code": code, "newPassword": NEW_PASSWORD}
    check(guest.post("/api/auth/reset-password", json=body), 200)
    check(login(guest, email), 401, "INVALID_CREDENTIALS")
    check(login(guest, email, NEW_PASSWORD), 200)


def test_a10_orders_require_login(guest):
    check(guest.get("/api/orders"), 401, "AUTH_REQUIRED")


def test_a11_bind_edu_email(make_user):
    taken = make_user().email
    user = make_user(verified=False)
    url = "/api/auth/edu/send-code"
    user.fail("post", url, 400, "INVALID_EDU_EMAIL", json={"eduEmail": "someone@qq.com"})
    user.fail("post", url, 409, "EDU_EMAIL_TAKEN", json={"eduEmail": taken})


def test_a12_code_cooldown(guest):
    send_code(guest, "new@qq.com")
    check(guest.post("/api/auth/send-register-code", json={"email": "new@qq.com"}), 429, "RATE_LIMITED")
