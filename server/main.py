import base64
import io
import json
import re
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from .auth import (
    create_code,
    hash_password,
    is_njust_edu_email,
    is_valid_email,
    mask_email,
    normalize_email,
    sign_session,
    verify_code,
    verify_password,
    verify_session,
)
from .config import (
    DESIGN_DIR,
    DOWNLOADS_DIR,
    SESSION_COOKIE,
    SESSION_TTL,
    UPLOADS_DIR,
    get_app_version_info,
    get_runtime_flags,
    get_smtp_config,
)
from .db import SEED_ITEMS, create_welcome_thread, get_conn, init_db, reset_seed_items
from .mailer import send_notification_email, send_verification_email
from .moderation import find_blocked_keyword

CAMPUSES = {"南京校区", "江阴校区", "盱眙基地"}
CATEGORIES = {"教材", "电子", "生活", "服饰", "运动", "文具", "家具", "其他"}
CONDITIONS = {"全新", "几乎全新", "九成新", "八成新", "七成新"}
TRADES = {"面交", "自提", "可邮寄", "可小刀"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="理淘 Litao · 南理工校园二手交易平台 API", lifespan=lifespan)


@app.exception_handler(ApiError)
async def api_error_handler(_req: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})


def get_db():
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()


def get_optional_user(request: Request, conn=Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    parsed = verify_session(token)
    if not parsed:
        return None
    uid, tok_ver = parsed
    row = conn.execute("SELECT * FROM users WHERE id = ? AND is_seed = 0", (uid,)).fetchone()
    if not row or int(row["token_version"] or 1) != tok_ver:
        return None
    return row


def require_user(user=Depends(get_optional_user)):
    if not user:
        raise ApiError(401, "AUTH_REQUIRED", "请先登录后再操作")
    if user["is_banned"]:
        reason = user["ban_reason"] or "违反校园二手交易规范"
        raise ApiError(403, "ACCOUNT_BANNED", f"账号已被限制使用：{reason}")
    return user


def require_edu_verified(user=Depends(require_user)):
    if not user["edu_verified"]:
        raise ApiError(403, "EDU_EMAIL_REQUIRED", "需关联南理工教育邮箱（@njust.edu.cn）后方可发布与交易")
    return user


def _is_admin(user) -> bool:
    if not user:
        return False
    if bool(user["is_admin"]):
        return True
    admins = get_runtime_flags()["admin_emails"]
    if (user["email"] or "").lower() in admins:
        return True
    if user["edu_verified"] and (user["edu_email"] or "").lower() in admins:
        return True
    return False


def require_admin(user=Depends(require_user)):
    if not _is_admin(user):
        raise ApiError(403, "ADMIN_REQUIRED", "仅平台管理员可执行此操作")
    return user


def _assert_clean_content(*texts: Optional[str]) -> None:
    hit = find_blocked_keyword(*texts)
    if hit:
        raise ApiError(400, "CONTENT_MODERATION", f"内容包含违禁或高危词汇（「{hit}」），请修改后再提交")


_NOTIFY_COOLDOWN: dict[str, float] = {}


def _base_url(request: Optional[Request]) -> str:
    if request is None:
        return ""
    return str(request.base_url).rstrip("/")


def _queue_user_email(
    background_tasks: BackgroundTasks,
    user_row,
    subject: str,
    heading: str,
    lines: list[str],
    cta_label: str = "打开理淘查看",
    cta_url: str = "",
    cooldown_key: Optional[str] = None,
    cooldown_sec: int = 900,
) -> None:
    if not user_row or user_row["is_seed"] or not user_row["notify"] or user_row["is_banned"]:
        return
    if cooldown_key:
        now = time.time()
        last = _NOTIFY_COOLDOWN.get(cooldown_key, 0.0)
        if now - last < cooldown_sec:
            return
        _NOTIFY_COOLDOWN[cooldown_key] = now
    to_email = user_row["edu_email"] if (user_row["edu_verified"] and user_row["edu_email"]) else user_row["email"]
    if not to_email:
        return
    background_tasks.add_task(send_notification_email, to_email, subject, heading, lines, cta_label, cta_url)


def _format_ts(ts: int) -> str:
    now = int(time.time())
    diff = now - ts
    if diff < 90:
        return "刚刚"
    if diff < 3600:
        return f"{diff // 60}分钟前"
    dt = datetime.fromtimestamp(ts)
    today = datetime.now().date()
    if dt.date() == today:
        return dt.strftime("%H:%M")
    return dt.strftime("%m-%d")


def _unread_total(conn, user_id: str) -> int:
    row = conn.execute(
        """
        SELECT COALESCE(SUM(
            CASE WHEN buyer_id = ? THEN unread_buyer
                 WHEN seller_id = ? THEN unread_seller
                 ELSE 0 END
        ), 0) AS total
        FROM threads
        WHERE buyer_id = ? OR seller_id = ?
        """,
        (user_id, user_id, user_id, user_id),
    ).fetchone()
    return int(row["total"] or 0) if row else 0


_RATE_BUCKETS: dict[str, list[float]] = {}


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if fwd:
        return fwd
    return request.client.host if request.client else "unknown"


def _check_rate_limit(key: str, limit: int, window_sec: int) -> None:
    now = time.time()
    cutoff = now - window_sec
    bucket = [t for t in _RATE_BUCKETS.get(key, []) if t > cutoff]
    if len(bucket) >= limit:
        _RATE_BUCKETS[key] = bucket
        raise ApiError(429, "RATE_LIMITED", "操作过于频繁，请稍后再试")
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket


def _allowed_img_path(url: str) -> bool:
    clean = (url or "").strip()
    if not clean or ".." in clean:
        return False
    return clean.startswith("uploads/") or clean.startswith("assets/")


def _is_blocked_pair(conn, user_a: str, user_b: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM blocks WHERE (blocker_id = ? AND blocked_id = ?) OR (blocker_id = ? AND blocked_id = ?) LIMIT 1",
        (user_a, user_b, user_b, user_a),
    ).fetchone()
    return row is not None


def _user_trade_stats(conn, user_id: str) -> dict:
    sold_cnt = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE seller_id = ? AND status = '已完成'",
        (user_id,),
    ).fetchone()[0]
    rev = conn.execute(
        "SELECT COUNT(*) AS cnt, AVG(rating) AS avg_r FROM reviews WHERE reviewee_id = ?",
        (user_id,),
    ).fetchone()
    rcnt = int(rev["cnt"] or 0) if rev else 0
    ravg = round(float(rev["avg_r"]), 1) if (rev and rcnt > 0 and rev["avg_r"] is not None) else None
    return {"soldCount": int(sold_cnt), "ratingAvg": ravg, "reviewCount": rcnt}


def _serialize_user(conn, user) -> dict:
    uid = user["id"]
    post_cnt = conn.execute("SELECT COUNT(*) FROM items WHERE seller_id = ?", (uid,)).fetchone()[0]
    fav_cnt = conn.execute("SELECT COUNT(*) FROM favorites WHERE user_id = ?", (uid,)).fetchone()[0]
    order_cnt = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE buyer_id = ? OR seller_id = ?", (uid, uid)
    ).fetchone()[0]
    thread_cnt = conn.execute(
        "SELECT COUNT(*) FROM threads WHERE buyer_id = ? OR seller_id = ?", (uid, uid)
    ).fetchone()[0]
    stats = _user_trade_stats(conn, uid)
    flags = get_runtime_flags()
    return {
        "id": uid,
        "email": user["email"],
        "emailMasked": mask_email(user["email"]),
        "name": user["name"],
        "avatar": user["name"][0] if user["name"] else "我",
        "avatarUrl": user["avatar_url"] or "",
        "bio": user["bio"] or "",
        "campus": user["campus"],
        "notify": bool(user["notify"]),
        "eduEmail": user["edu_email"],
        "eduEmailMasked": mask_email(user["edu_email"]) if user["edu_email"] else None,
        "eduVerified": bool(user["edu_verified"]),
        "postCount": int(post_cnt),
        "favCount": int(fav_cnt),
        "orderCount": int(order_cnt),
        "msgCount": int(thread_cnt),
        "unreadTotal": _unread_total(conn, uid),
        "soldCount": stats["soldCount"],
        "ratingAvg": stats["ratingAvg"],
        "reviewCount": stats["reviewCount"],
        "isAdmin": _is_admin(user),
        "devEndpointsEnabled": flags["enable_dev_endpoints"],
    }


def _serialize_item(row, viewer_id: Optional[str] = None, seller_stats: Optional[dict] = None) -> dict:
    try:
        imgs = json.loads(row["images_json"]) or [row["ph"]]
    except Exception:
        imgs = [row["ph"]]
    keys = row.keys()
    seller_obj = {
        "id": row["seller_id"],
        "name": row["seller_name"],
        "campus": row["seller_campus"],
        "eduVerified": bool(row["seller_verified"]),
        "avatarUrl": (row["seller_avatar_url"] or "") if "seller_avatar_url" in keys else "",
    }
    if seller_stats:
        seller_obj.update(seller_stats)
    return {
        "id": row["id"],
        "title": row["title"],
        "price": int(row["price"]) if float(row["price"]).is_integer() else round(float(row["price"]), 2),
        "category": row["category"],
        "condition": row["condition"],
        "description": row["description"],
        "images": imgs,
        "ph": row["ph"],
        "seller": seller_obj,
        "badge": row["badge"] or "",
        "trade": row["trade"] or "面交",
        "status": row["status"],
        "views": int(row["views"] or 0) if "views" in keys else 0,
        "favCount": int(row["fav_count"] or 0) if "fav_count" in keys else 0,
        "createTime": row["create_time"],
        "owner": "me" if (viewer_id and row["seller_id"] == viewer_id) else "other",
    }


def _seed_auto_reply(seller_name: str, campus: str, is_system: bool, msg: str) -> str:
    if is_system:
        return "收到啦！理淘（Litao）仅支持完成 @njust.edu.cn 教育邮箱认证的同学发布和交易，祝你在校内淘到好物～"
    if re.search(r"刀|便宜|少点|优惠|最低", msg):
        return f"同学诚心要的话可以小刀一点，我在{campus}，方便当面看货再定～"
    if re.search(r"哪|地址|地点|面交|自提|校区|门|图书馆|时间|几点", msg):
        return f"我这边下午或晚自习后都方便，{campus}图书馆门口或食堂附近面交都行～"
    if re.search(r"在吗|还有|还在|卖掉", msg):
        return "还在的哦！已经认证校园身份的话，可以直接点底部「发起交易」约面交～"
    if re.search(r"新|成色|坏|划痕|配件|电池", msg):
        return "成色和描述完全一致，支持当面验货，没问题再确认成交。"
    return f"好的同学，已收到你的消息！我们在{campus}校内约时间面交就行～"


def _set_session_cookie(
    response: Response,
    user_id: str,
    request: Optional[Request] = None,
    token_version: int = 1,
) -> None:
    token = sign_session(user_id, token_version)
    is_https = False
    if request is not None:
        proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        is_https = request.url.scheme == "https" or proto == "https"
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
    )


# ---------- Schemas ----------

class SendCodeBody(BaseModel):
    email: str


class RegisterBody(BaseModel):
    email: str
    code: str
    password: str = Field(min_length=6, max_length=64)
    name: str = Field(min_length=1, max_length=20)
    campus: str = "南京校区"


class LoginBody(BaseModel):
    email: str
    password: str


class ResetPasswordBody(BaseModel):
    email: str
    code: str
    newPassword: str = Field(min_length=6, max_length=64)


class ChangePasswordBody(BaseModel):
    oldPassword: str
    newPassword: str = Field(min_length=6, max_length=64)


class UpdateMeBody(BaseModel):
    name: Optional[str] = None
    campus: Optional[str] = None
    notify: Optional[bool] = None
    bio: Optional[str] = None
    avatarUrl: Optional[str] = None


class EduSendCodeBody(BaseModel):
    eduEmail: str


class EduVerifyBody(BaseModel):
    eduEmail: str
    code: str


class CreateItemBody(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    price: float = Field(ge=0, le=99999)
    category: str
    condition: str = "九成新"
    description: str = Field(min_length=1, max_length=500)
    trade: str = "面交"
    images: list[str] = Field(min_length=1, max_length=6)
    ph: str = "box"


class UpdateItemBody(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    price: float = Field(ge=0, le=99999)
    category: str
    condition: str = "九成新"
    description: str = Field(min_length=1, max_length=500)
    trade: str = "面交"
    images: list[str] = Field(min_length=1, max_length=6)
    ph: str = "box"


class ItemStatusBody(BaseModel):
    status: str


class CreateCommentBody(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class InquiryBody(BaseModel):
    itemId: str
    text: Optional[str] = None


class ChatSendBody(BaseModel):
    text: str = Field(default="", max_length=500)
    imageUrl: str = ""


class CreateOrderBody(BaseModel):
    itemId: str
    campus: Optional[str] = None
    meetupNote: str = ""


class UpdateOrderBody(BaseModel):
    action: str


class CreateReviewBody(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=200)


class CreateReportBody(BaseModel):
    targetType: str
    targetId: str
    reason: str = Field(min_length=1, max_length=40)
    detail: str = Field(default="", max_length=300)


class DeleteAccountBody(BaseModel):
    password: str


class AdminReportActionBody(BaseModel):
    action: str
    note: str = Field(default="", max_length=200)


class AdminBanBody(BaseModel):
    banned: bool
    reason: str = Field(default="", max_length=120)


class AdminItemTakedownBody(BaseModel):
    status: str


# ---------- Auth & Account ----------

@app.get("/api/health")
def health(response: Response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    return {"ok": True, "smtpEnabled": get_smtp_config()["enabled"]}


@app.get("/api/me")
def get_me(user=Depends(get_optional_user), conn=Depends(get_db)):
    smtp_on = get_smtp_config()["enabled"]
    if not user:
        return {"user": None, "smtpEnabled": smtp_on}
    return {"user": _serialize_user(conn, user), "smtpEnabled": smtp_on}


def _find_user_by_any_email(conn, email: str):
    """Look up a non-seed account by registration email or verified NJUST campus email."""
    return conn.execute(
        "SELECT * FROM users WHERE (email = ? OR (edu_email = ? AND edu_verified = 1)) AND is_seed = 0",
        (email, email),
    ).fetchone()


@app.post("/api/auth/send-register-code")
def send_register_code(body: SendCodeBody, conn=Depends(get_db)):
    email = normalize_email(body.email)
    if not is_valid_email(email):
        raise ApiError(400, "INVALID_EMAIL", "请输入有效的邮箱地址")
    taken = conn.execute("SELECT id FROM users WHERE email = ? OR edu_email = ?", (email, email)).fetchone()
    if taken:
        raise ApiError(409, "EMAIL_TAKEN", "该邮箱已注册或已被绑定，请直接登录")

    code, err = create_code(conn, email, "register")
    if err:
        raise ApiError(429, "RATE_LIMITED", err)
    try:
        mail_res = send_verification_email(email, code, "register")
    except Exception as exc:
        raise ApiError(500, "MAIL_FAILED", f"邮件发送失败：{exc}")
    return {"ok": True, "message": "验证码已发送，请查收邮件", **mail_res}


@app.post("/api/auth/register")
def register(body: RegisterBody, request: Request, response: Response, conn=Depends(get_db)):
    email = normalize_email(body.email)
    name = body.name.strip()
    campus = body.campus if body.campus in CAMPUSES else "南京校区"
    if not is_valid_email(email):
        raise ApiError(400, "INVALID_EMAIL", "请输入有效的邮箱地址")
    if not name:
        raise ApiError(400, "INVALID_NAME", "请输入昵称")
    _assert_clean_content(name)

    taken = conn.execute("SELECT id FROM users WHERE email = ? OR edu_email = ?", (email, email)).fetchone()
    if taken:
        raise ApiError(409, "EMAIL_TAKEN", "该邮箱已注册或已被绑定，请直接登录")

    ok, err = verify_code(conn, email, "register", body.code)
    if not ok:
        raise ApiError(400, "INVALID_CODE", err)

    uid = "u_" + uuid.uuid4().hex[:10]
    now = int(time.time())
    is_edu = is_njust_edu_email(email)
    conn.execute(
        """
        INSERT INTO users (id, email, password_hash, name, campus, notify, edu_email, edu_verified, edu_verified_at, is_seed, created_at)
        VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, 0, ?)
        """,
        (
            uid,
            email,
            hash_password(body.password),
            name,
            campus,
            email if is_edu else None,
            1 if is_edu else 0,
            now if is_edu else None,
            now,
        ),
    )
    conn.commit()
    create_welcome_thread(conn, uid)
    _set_session_cookie(response, uid, request, token_version=1)
    user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return {"ok": True, "user": _serialize_user(conn, user)}


@app.post("/api/auth/login")
def login(body: LoginBody, request: Request, response: Response, conn=Depends(get_db)):
    email = normalize_email(body.email)
    _check_rate_limit(f"login:{_client_ip(request)}:{email}", limit=10, window_sec=300)
    user = _find_user_by_any_email(conn, email)
    if not user or not verify_password(body.password, user["password_hash"]):
        raise ApiError(401, "INVALID_CREDENTIALS", "邮箱或密码不正确")
    if user["is_banned"]:
        reason = user["ban_reason"] or "违反校园二手交易规范"
        raise ApiError(403, "ACCOUNT_BANNED", f"账号已被封禁：{reason}")
    _set_session_cookie(response, user["id"], request, token_version=int(user["token_version"] or 1))
    return {"ok": True, "user": _serialize_user(conn, user)}


@app.post("/api/auth/send-reset-code")
def send_reset_code(body: SendCodeBody, conn=Depends(get_db)):
    email = normalize_email(body.email)
    if not is_valid_email(email):
        raise ApiError(400, "INVALID_EMAIL", "请输入有效的邮箱地址")
    user = _find_user_by_any_email(conn, email)
    if not user:
        raise ApiError(404, "ACCOUNT_NOT_FOUND", "该邮箱尚未注册或未关联任何账号")

    code, err = create_code(conn, email, "reset_password", user["id"])
    if err:
        raise ApiError(429, "RATE_LIMITED", err)
    try:
        mail_res = send_verification_email(email, code, "reset_password")
    except Exception as exc:
        raise ApiError(500, "MAIL_FAILED", f"邮件发送失败：{exc}")
    return {"ok": True, "message": "密码重置验证码已发送", **mail_res}


@app.post("/api/auth/reset-password")
def reset_password(body: ResetPasswordBody, conn=Depends(get_db)):
    email = normalize_email(body.email)
    if not is_valid_email(email):
        raise ApiError(400, "INVALID_EMAIL", "请输入有效的邮箱地址")
    user = _find_user_by_any_email(conn, email)
    if not user:
        raise ApiError(404, "ACCOUNT_NOT_FOUND", "该邮箱尚未注册或未关联任何账号")

    ok, err = verify_code(conn, email, "reset_password", body.code, user["id"])
    if not ok:
        raise ApiError(400, "INVALID_CODE", err)

    conn.execute(
        "UPDATE users SET password_hash = ?, token_version = COALESCE(token_version, 1) + 1 WHERE id = ?",
        (hash_password(body.newPassword), user["id"]),
    )
    conn.commit()
    return {"ok": True, "message": "密码已重置，所有旧设备登录态已失效，请使用新密码登录"}


@app.post("/api/auth/change-password")
def change_password(
    body: ChangePasswordBody,
    request: Request,
    response: Response,
    user=Depends(require_user),
    conn=Depends(get_db),
):
    if not verify_password(body.oldPassword, user["password_hash"]):
        raise ApiError(400, "INVALID_PASSWORD", "当前密码不正确")
    new_ver = int(user["token_version"] or 1) + 1
    conn.execute(
        "UPDATE users SET password_hash = ?, token_version = ? WHERE id = ?",
        (hash_password(body.newPassword), new_ver, user["id"]),
    )
    conn.commit()
    _set_session_cookie(response, user["id"], request, token_version=new_ver)
    return {"ok": True, "message": "密码修改成功，其他已登录设备已下线"}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    return {"ok": True}


def _cleanup_upload_file(rel_url: str) -> None:
    clean = (rel_url or "").strip()
    if not clean.startswith("uploads/") or ".." in clean:
        return
    fname = clean.split("/", 1)[1]
    target = (UPLOADS_DIR / fname).resolve()
    try:
        if target.parent == UPLOADS_DIR.resolve() and target.is_file():
            target.unlink(missing_ok=True)
    except Exception:
        pass


@app.post("/api/me/delete")
def delete_my_account(
    body: DeleteAccountBody,
    response: Response,
    user=Depends(require_user),
    conn=Depends(get_db),
):
    if not verify_password(body.password, user["password_hash"]):
        raise ApiError(400, "INVALID_PASSWORD", "密码不正确，无法注销账号")
    active_orders = int(
        conn.execute(
            "SELECT COUNT(*) FROM orders WHERE (buyer_id = ? OR seller_id = ?) AND status = '待面交'",
            (user["id"], user["id"]),
        ).fetchone()[0]
    )
    if active_orders > 0:
        raise ApiError(409, "ACTIVE_ORDERS", "您还有进行中的「待面交」交易，请先完成或取消后再注销")

    img_paths: list[str] = []
    if user["avatar_url"]:
        img_paths.append(user["avatar_url"])
    for row in conn.execute("SELECT images_json FROM items WHERE seller_id = ?", (user["id"],)).fetchall():
        try:
            for img in json.loads(row["images_json"] or "[]"):
                img_paths.append(str(img))
        except Exception:
            pass

    conn.execute("DELETE FROM items WHERE seller_id = ?", (user["id"],))
    conn.execute("DELETE FROM thread_messages WHERE sender_id = ?", (user["id"],))
    conn.execute(
        "DELETE FROM email_codes WHERE user_id = ? OR email = ? OR email = ?",
        (user["id"], user["email"], user["edu_email"] or ""),
    )
    conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
    conn.commit()

    for p in img_paths:
        _cleanup_upload_file(p)
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    return {"ok": True, "message": "账号及个人发布数据已永久注销"}


@app.patch("/api/me")
def update_me(body: UpdateMeBody, user=Depends(require_user), conn=Depends(get_db)):
    name = body.name.strip() if body.name is not None else user["name"]
    if not name or len(name) > 20:
        raise ApiError(400, "INVALID_NAME", "昵称长度需在 1–20 个字符之间")
    campus = body.campus if body.campus is not None else user["campus"]
    if campus not in CAMPUSES:
        raise ApiError(400, "INVALID_CAMPUS", "请选择有效的南理工校区")
    notify = int(body.notify) if body.notify is not None else int(user["notify"])
    bio = body.bio.strip() if body.bio is not None else (user["bio"] or "")
    if len(bio) > 80:
        raise ApiError(400, "INVALID_BIO", "个人简介不能超过 80 个字符")
    _assert_clean_content(name, bio)
    avatar_url = user["avatar_url"] or ""
    if body.avatarUrl is not None:
        cleaned_av = body.avatarUrl.strip()
        if cleaned_av and not _allowed_img_path(cleaned_av):
            raise ApiError(400, "INVALID_AVATAR", "无效的头像路径")
        avatar_url = cleaned_av

    conn.execute(
        "UPDATE users SET name = ?, campus = ?, notify = ?, bio = ?, avatar_url = ? WHERE id = ?",
        (name, campus, notify, bio, avatar_url, user["id"]),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"ok": True, "user": _serialize_user(conn, updated)}


@app.post("/api/auth/edu/send-code")
def send_edu_code(body: EduSendCodeBody, user=Depends(require_user), conn=Depends(get_db)):
    edu_email = normalize_email(body.eduEmail)
    if not is_njust_edu_email(edu_email):
        raise ApiError(400, "INVALID_EDU_EMAIL", "仅支持南京理工大学教育邮箱（@njust.edu.cn）")
    if user["edu_verified"] and user["edu_email"] == edu_email:
        raise ApiError(400, "ALREADY_VERIFIED", "当前账号已绑定该教育邮箱")

    conflict = conn.execute(
        "SELECT id FROM users WHERE (edu_email = ? OR email = ?) AND id != ?",
        (edu_email, edu_email, user["id"]),
    ).fetchone()
    if conflict:
        raise ApiError(409, "EDU_EMAIL_TAKEN", "该南理工教育邮箱已被其他账号关联")

    code, err = create_code(conn, edu_email, "edu_bind", user["id"])
    if err:
        raise ApiError(429, "RATE_LIMITED", err)
    try:
        mail_res = send_verification_email(edu_email, code, "edu_bind")
    except Exception as exc:
        raise ApiError(500, "MAIL_FAILED", f"邮件发送失败：{exc}")
    return {"ok": True, "message": "南理工邮箱验证码已发送", **mail_res}


@app.post("/api/auth/edu/verify")
def verify_edu(body: EduVerifyBody, user=Depends(require_user), conn=Depends(get_db)):
    edu_email = normalize_email(body.eduEmail)
    if not is_njust_edu_email(edu_email):
        raise ApiError(400, "INVALID_EDU_EMAIL", "仅支持南京理工大学教育邮箱（@njust.edu.cn）")

    conflict = conn.execute(
        "SELECT id FROM users WHERE (edu_email = ? OR email = ?) AND id != ?",
        (edu_email, edu_email, user["id"]),
    ).fetchone()
    if conflict:
        raise ApiError(409, "EDU_EMAIL_TAKEN", "该南理工教育邮箱已被其他账号关联")

    ok, err = verify_code(conn, edu_email, "edu_bind", body.code, user["id"])
    if not ok:
        raise ApiError(400, "INVALID_CODE", err)

    now = int(time.time())
    conn.execute(
        "UPDATE users SET edu_email = ?, edu_verified = 1, edu_verified_at = ? WHERE id = ?",
        (edu_email, now, user["id"]),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"ok": True, "user": _serialize_user(conn, updated)}


# ---------- Items, Uploads, Comments & Seller Profile ----------

ITEM_SELECT_SQL = """
    SELECT i.*,
           u.name AS seller_name,
           u.campus AS seller_campus,
           u.edu_verified AS seller_verified,
           u.avatar_url AS seller_avatar_url,
           (SELECT COUNT(*) FROM favorites f WHERE f.item_id = i.id) AS fav_count
    FROM items i
    JOIN users u ON u.id = i.seller_id
"""


@app.get("/api/items")
def list_items(
    cat: str = "全部",
    campus: str = "全部",
    sort: str = "综合",
    maxPrice: float = 0,
    q: str = "",
    page: int = 1,
    limit: int = 20,
    user=Depends(get_optional_user),
    conn=Depends(get_db),
):
    page = max(1, page)
    limit = max(1, min(limit, 50))
    offset = (page - 1) * limit

    where_clauses = ["i.status = '在售'"]
    params: list = []
    if cat and cat != "全部":
        where_clauses.append("i.category = ?")
        params.append(cat)
    if campus and campus != "全部" and campus in CAMPUSES:
        where_clauses.append("u.campus = ?")
        params.append(campus)
    if maxPrice and maxPrice > 0:
        where_clauses.append("i.price <= ?")
        params.append(maxPrice)
    kw = (q or "").strip().lower()
    if kw:
        like = f"%{kw}%"
        where_clauses.append(
            "(LOWER(i.title) LIKE ? OR LOWER(i.description) LIKE ? OR LOWER(i.category) LIKE ? OR LOWER(u.name) LIKE ?)"
        )
        params.extend([like, like, like, like])
    if user:
        where_clauses.append("i.seller_id NOT IN (SELECT blocked_id FROM blocks WHERE blocker_id = ?)")
        params.append(user["id"])

    where_sql = " AND ".join(where_clauses)
    total = int(
        conn.execute(
            f"SELECT COUNT(*) FROM items i JOIN users u ON u.id = i.seller_id WHERE {where_sql}",
            params,
        ).fetchone()[0]
    )

    order_sql = "ORDER BY i.price ASC, i.created_ts DESC" if sort == "价格" else "ORDER BY i.created_ts DESC, i.price ASC"
    rows = conn.execute(
        f"{ITEM_SELECT_SQL} WHERE {where_sql} {order_sql} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    vid = user["id"] if user else None
    return {
        "items": [_serialize_item(r, vid) for r in rows],
        "total": total,
        "page": page,
        "limit": limit,
        "hasMore": (offset + len(rows)) < total,
    }


@app.get("/api/items/{item_id}")
def get_item(item_id: str, user=Depends(get_optional_user), conn=Depends(get_db)):
    exists = conn.execute("SELECT seller_id FROM items WHERE id = ?", (item_id,)).fetchone()
    if not exists:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在或已被删除")
    conn.execute("UPDATE items SET views = views + 1 WHERE id = ?", (item_id,))
    conn.commit()

    row = conn.execute(f"{ITEM_SELECT_SQL} WHERE i.id = ?", (item_id,)).fetchone()
    vid = user["id"] if user else None
    stats = _user_trade_stats(conn, row["seller_id"])
    return {"item": _serialize_item(row, vid, seller_stats=stats)}


@app.get("/api/me/items")
def my_items(user=Depends(require_user), conn=Depends(get_db)):
    rows = conn.execute(
        f"{ITEM_SELECT_SQL} WHERE i.seller_id = ? ORDER BY i.created_ts DESC",
        (user["id"],),
    ).fetchall()
    return {"items": [_serialize_item(r, user["id"]) for r in rows]}


async def _read_image_bytes(request: Request, file: Optional[UploadFile]) -> bytes:
    raw_bytes = None
    if file is not None:
        raw_bytes = await file.read()
    else:
        try:
            body = await request.json()
            data_url = (body or {}).get("dataUrl", "")
            if "," in data_url:
                raw_bytes = base64.b64decode(data_url.split(",", 1)[1])
        except Exception:
            raw_bytes = None
    if not raw_bytes or len(raw_bytes) > 8 * 1024 * 1024:
        raise ApiError(400, "INVALID_IMAGE", "请上传 8MB 以内的有效图片")
    return raw_bytes


@app.post("/api/upload")
async def upload_image(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    user=Depends(require_edu_verified),
):
    raw_bytes = await _read_image_bytes(request, file)
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes)))
        if im.mode != "RGB":
            im = im.convert("RGB")
        im.thumbnail((960, 960), Image.Resampling.LANCZOS)
        fname = f"{uuid.uuid4().hex[:14]}.jpg"
        im.save(UPLOADS_DIR / fname, "JPEG", quality=84, optimize=True)
    except Exception:
        raise ApiError(400, "INVALID_IMAGE", "图片解析失败，请换一张图片")

    return {"ok": True, "url": f"uploads/{fname}"}


@app.post("/api/upload-avatar")
async def upload_avatar(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    user=Depends(require_user),
):
    raw_bytes = await _read_image_bytes(request, file)
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes)))
        if im.mode != "RGB":
            im = im.convert("RGB")
        im = ImageOps.fit(im, (320, 320), Image.Resampling.LANCZOS)
        fname = f"av_{uuid.uuid4().hex[:12]}.jpg"
        im.save(UPLOADS_DIR / fname, "JPEG", quality=86, optimize=True)
    except Exception:
        raise ApiError(400, "INVALID_IMAGE", "头像解析失败，请换一张图片")

    return {"ok": True, "url": f"uploads/{fname}"}


def _validate_item_payload(body: CreateItemBody | UpdateItemBody) -> tuple[str, str, str, str]:
    if body.category not in CATEGORIES:
        raise ApiError(400, "INVALID_CATEGORY", "请选择有效的商品分类")
    condition = body.condition if body.condition in CONDITIONS else "九成新"
    trade = body.trade if body.trade in TRADES else "面交"
    title = body.title.strip()
    desc = body.description.strip()
    if not title or not desc:
        raise ApiError(400, "INVALID_FORM", "请把商品标题和描述填写完整")
    _assert_clean_content(title, desc)
    return title, desc, condition, trade


@app.post("/api/items")
def create_item(body: CreateItemBody, user=Depends(require_edu_verified), conn=Depends(get_db)):
    title, desc, condition, trade = _validate_item_payload(body)

    iid = "i_" + uuid.uuid4().hex[:10]
    now = int(time.time())
    today = datetime.now().strftime("%Y-%m-%d")
    conn.execute(
        """
        INSERT INTO items (id, title, price, category, condition, description, images_json, ph, seller_id, badge, trade, status, views, create_time, created_ts)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, '在售', 0, ?, ?)
        """,
        (
            iid,
            title,
            body.price,
            body.category,
            condition,
            desc,
            json.dumps(body.images[:6], ensure_ascii=False),
            body.ph or "box",
            user["id"],
            trade,
            today,
            now,
        ),
    )
    conn.commit()
    row = conn.execute(f"{ITEM_SELECT_SQL} WHERE i.id = ?", (iid,)).fetchone()
    return {"ok": True, "item": _serialize_item(row, user["id"])}


@app.patch("/api/items/{item_id}")
def update_item(item_id: str, body: UpdateItemBody, user=Depends(require_edu_verified), conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    if row["seller_id"] != user["id"]:
        raise ApiError(403, "FORBIDDEN", "只能编辑自己发布的商品")
    if row["status"] not in {"在售", "已下架"}:
        raise ApiError(400, "ORDER_ACTIVE", f"当前商品状态为「{row['status']}」，暂不可编辑内容")

    title, desc, condition, trade = _validate_item_payload(body)
    conn.execute(
        """
        UPDATE items
        SET title = ?, price = ?, category = ?, condition = ?, description = ?, images_json = ?, ph = ?, trade = ?
        WHERE id = ?
        """,
        (
            title,
            body.price,
            body.category,
            condition,
            desc,
            json.dumps(body.images[:6], ensure_ascii=False),
            body.ph or row["ph"],
            trade,
            item_id,
        ),
    )
    conn.commit()
    updated = conn.execute(f"{ITEM_SELECT_SQL} WHERE i.id = ?", (item_id,)).fetchone()
    return {"ok": True, "item": _serialize_item(updated, user["id"])}


@app.patch("/api/items/{item_id}/status")
def set_item_status(item_id: str, body: ItemStatusBody, user=Depends(require_edu_verified), conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    if row["seller_id"] != user["id"]:
        raise ApiError(403, "FORBIDDEN", "只能管理自己发布的商品")
    if body.status not in {"在售", "已下架"}:
        raise ApiError(400, "INVALID_STATUS", "状态仅支持 在售 / 已下架")
    if row["status"] in {"已预订", "已售出"}:
        raise ApiError(400, "ORDER_ACTIVE", f"当前商品状态为「{row['status']}」，请先在交易管理中处理订单")

    conn.execute("UPDATE items SET status = ? WHERE id = ?", (body.status, item_id))
    conn.commit()
    return {"ok": True, "status": body.status}


@app.delete("/api/items/{item_id}")
def delete_item(item_id: str, user=Depends(require_user), conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    if row["seller_id"] != user["id"]:
        raise ApiError(403, "FORBIDDEN", "只能删除自己发布的商品")
    conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    conn.commit()
    return {"ok": True}


# ---------- Public Item Comments & Seller Profile ----------

def _serialize_comment(r, seller_id: str) -> dict:
    return {
        "id": r["id"],
        "userId": r["user_id"],
        "name": r["user_name"],
        "avatar": r["user_name"][0] if r["user_name"] else "友",
        "avatarUrl": r["user_avatar_url"] or "",
        "campus": r["user_campus"],
        "eduVerified": bool(r["user_verified"]),
        "isSeller": r["user_id"] == seller_id,
        "text": r["text"],
        "time": _format_ts(int(r["created_at"])),
    }


@app.get("/api/items/{item_id}/comments")
def list_item_comments(item_id: str, conn=Depends(get_db)):
    item = conn.execute("SELECT seller_id FROM items WHERE id = ?", (item_id,)).fetchone()
    if not item:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    rows = conn.execute(
        """
        SELECT c.*, u.name AS user_name, u.avatar_url AS user_avatar_url,
               u.campus AS user_campus, u.edu_verified AS user_verified
        FROM item_comments c
        JOIN users u ON u.id = c.user_id
        WHERE c.item_id = ?
        ORDER BY c.id ASC
        """,
        (item_id,),
    ).fetchall()
    return {"comments": [_serialize_comment(r, item["seller_id"]) for r in rows]}


@app.post("/api/items/{item_id}/comments")
def add_item_comment(item_id: str, body: CreateCommentBody, user=Depends(require_edu_verified), conn=Depends(get_db)):
    item = conn.execute("SELECT seller_id FROM items WHERE id = ?", (item_id,)).fetchone()
    if not item:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    text = body.text.strip()
    if not text:
        raise ApiError(400, "EMPTY_COMMENT", "留言内容不能为空")
    _assert_clean_content(text)
    if _is_blocked_pair(conn, user["id"], item["seller_id"]):
        raise ApiError(403, "USER_BLOCKED", "当前无法在该商品下留言")

    now = int(time.time())
    cur = conn.execute(
        "INSERT INTO item_comments (item_id, user_id, text, created_at) VALUES (?, ?, ?, ?)",
        (item_id, user["id"], text, now),
    )
    conn.commit()
    row = conn.execute(
        """
        SELECT c.*, u.name AS user_name, u.avatar_url AS user_avatar_url,
               u.campus AS user_campus, u.edu_verified AS user_verified
        FROM item_comments c
        JOIN users u ON u.id = c.user_id
        WHERE c.id = ?
        """,
        (cur.lastrowid,),
    ).fetchone()
    return {"ok": True, "comment": _serialize_comment(row, item["seller_id"])}


@app.get("/api/users/{user_id}")
def get_user_profile(user_id: str, viewer=Depends(get_optional_user), conn=Depends(get_db)):
    target = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not target:
        raise ApiError(404, "USER_NOT_FOUND", "用户不存在")
    stats = _user_trade_stats(conn, user_id)
    active_cnt = int(
        conn.execute("SELECT COUNT(*) FROM items WHERE seller_id = ? AND status = '在售'", (user_id,)).fetchone()[0]
    )
    vid = viewer["id"] if viewer else None
    is_blocked = False
    if vid and vid != user_id:
        is_blocked = (
            conn.execute(
                "SELECT 1 FROM blocks WHERE blocker_id = ? AND blocked_id = ?",
                (vid, user_id),
            ).fetchone()
            is not None
        )

    item_rows = conn.execute(
        f"{ITEM_SELECT_SQL} WHERE i.seller_id = ? AND i.status = '在售' ORDER BY i.created_ts DESC",
        (user_id,),
    ).fetchall()
    rev_rows = conn.execute(
        """
        SELECT r.*, u.name AS reviewer_name, u.avatar_url AS reviewer_avatar_url,
               i.title AS item_title, i.id AS item_id
        FROM reviews r
        JOIN users u ON u.id = r.reviewer_id
        JOIN orders o ON o.id = r.order_id
        JOIN items i ON i.id = o.item_id
        WHERE r.reviewee_id = ?
        ORDER BY r.created_at DESC
        LIMIT 20
        """,
        (user_id,),
    ).fetchall()

    return {
        "user": {
            "id": target["id"],
            "name": target["name"],
            "avatar": target["name"][0] if target["name"] else "友",
            "avatarUrl": target["avatar_url"] or "",
            "campus": target["campus"],
            "bio": target["bio"] or "",
            "eduVerified": bool(target["edu_verified"]),
            "activeCount": active_cnt,
            "soldCount": stats["soldCount"],
            "ratingAvg": stats["ratingAvg"],
            "reviewCount": stats["reviewCount"],
            "isBlocked": is_blocked,
            "isSelf": vid == user_id,
        },
        "items": [_serialize_item(r, vid) for r in item_rows],
        "reviews": [
            {
                "id": rv["id"],
                "rating": int(rv["rating"]),
                "comment": rv["comment"],
                "reviewerName": rv["reviewer_name"],
                "reviewerAvatar": rv["reviewer_name"][0] if rv["reviewer_name"] else "友",
                "reviewerAvatarUrl": rv["reviewer_avatar_url"] or "",
                "itemId": rv["item_id"],
                "itemTitle": rv["item_title"],
                "time": _format_ts(int(rv["created_at"])),
            }
            for rv in rev_rows
        ],
    }


# ---------- Favorites ----------

@app.get("/api/favorites")
def list_favorites(user=Depends(require_user), conn=Depends(get_db)):
    rows = conn.execute(
        """
        SELECT i.*, u.name AS seller_name, u.campus AS seller_campus,
               u.edu_verified AS seller_verified, u.avatar_url AS seller_avatar_url,
               (SELECT COUNT(*) FROM favorites f2 WHERE f2.item_id = i.id) AS fav_count
        FROM favorites f
        JOIN items i ON i.id = f.item_id
        JOIN users u ON u.id = i.seller_id
        WHERE f.user_id = ?
        ORDER BY f.created_at DESC
        """,
        (user["id"],),
    ).fetchall()
    items = [_serialize_item(r, user["id"]) for r in rows]
    return {"items": items, "ids": [x["id"] for x in items]}


@app.post("/api/favorites/{item_id}/toggle")
def toggle_favorite(item_id: str, user=Depends(require_user), conn=Depends(get_db)):
    exists = conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
    if not exists:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    fav = conn.execute(
        "SELECT 1 FROM favorites WHERE user_id = ? AND item_id = ?", (user["id"], item_id)
    ).fetchone()
    if fav:
        conn.execute("DELETE FROM favorites WHERE user_id = ? AND item_id = ?", (user["id"], item_id))
        on = False
    else:
        conn.execute(
            "INSERT INTO favorites (user_id, item_id, created_at) VALUES (?, ?, ?)",
            (user["id"], item_id, int(time.time())),
        )
        on = True
    conn.commit()
    cnt = conn.execute("SELECT COUNT(*) FROM favorites WHERE user_id = ?", (user["id"],)).fetchone()[0]
    return {"ok": True, "favorited": on, "count": int(cnt)}


# ---------- Threads & Messages ----------

def _serialize_msg(m, viewer_id: str) -> dict:
    return {
        "id": int(m["id"]),
        "dir": "out" if m["sender_id"] == viewer_id else "in",
        "text": m["text"],
        "imageUrl": (m["image_url"] or "") if "image_url" in m.keys() else "",
        "time": _format_ts(int(m["created_at"])),
    }


def _serialize_thread_row(conn, r, viewer_id: str) -> dict:
    is_buyer = r["buyer_id"] == viewer_id
    partner_id = r["seller_id"] if is_buyer else r["buyer_id"]
    partner = conn.execute(
        "SELECT id, name, campus, avatar_url, is_seed FROM users WHERE id = ?",
        (partner_id,),
    ).fetchone()
    pname = partner["name"] if partner else "南理工同学"
    p_avatar_url = (partner["avatar_url"] or "") if partner else ""
    is_sys = bool(r["is_system"])
    unread = int(r["unread_buyer"] if is_buyer else r["unread_seller"])
    partner_blocked = False
    if not is_sys and partner_id:
        partner_blocked = (
            conn.execute(
                "SELECT 1 FROM blocks WHERE blocker_id = ? AND blocked_id = ?",
                (viewer_id, partner_id),
            ).fetchone()
            is not None
        )
    item_row = None
    if r["item_id"] and not is_sys:
        item_row = conn.execute(f"{ITEM_SELECT_SQL} WHERE i.id = ?", (r["item_id"],)).fetchone()
    return {
        "id": r["id"],
        "itemId": r["item_id"] or "",
        "item": item_row["title"] if item_row else ("平台通知" if is_sys else "闲置商品"),
        "linkedItem": _serialize_item(item_row, viewer_id) if item_row else None,
        "system": is_sys,
        "partnerId": partner_id,
        "partnerAvatarUrl": p_avatar_url,
        "partnerBlocked": partner_blocked,
        "name": pname,
        "avatar": pname[0] if pname else "友",
        "avatarImg": "assets/njust-logo.svg" if is_sys else None,
        "bg": "#FFFFFF" if is_sys else "#7A288A",
        "text": r["last_text"],
        "time": _format_ts(int(r["updated_ts"])),
        "unread": unread,
    }


@app.get("/api/unread")
def get_unread_total(user=Depends(get_optional_user), conn=Depends(get_db)):
    if not user:
        return {"unreadTotal": 0}
    return {"unreadTotal": _unread_total(conn, user["id"])}


@app.get("/api/threads")
def list_threads(user=Depends(require_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT * FROM threads WHERE buyer_id = ? OR seller_id = ? ORDER BY updated_ts DESC",
        (user["id"], user["id"]),
    ).fetchall()
    return {"threads": [_serialize_thread_row(conn, r, user["id"]) for r in rows]}


@app.get("/api/threads/{thread_id}")
def get_thread(thread_id: str, afterId: int = 0, user=Depends(require_user), conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM threads WHERE id = ?", (thread_id,)).fetchone()
    if not row or (row["buyer_id"] != user["id"] and row["seller_id"] != user["id"]):
        raise ApiError(404, "THREAD_NOT_FOUND", "会话不存在")

    if row["buyer_id"] == user["id"] and row["unread_buyer"]:
        conn.execute("UPDATE threads SET unread_buyer = 0 WHERE id = ?", (thread_id,))
        conn.commit()
    elif row["seller_id"] == user["id"] and row["unread_seller"]:
        conn.execute("UPDATE threads SET unread_seller = 0 WHERE id = ?", (thread_id,))
        conn.commit()

    row = conn.execute("SELECT * FROM threads WHERE id = ?", (thread_id,)).fetchone()
    if afterId and afterId > 0:
        msgs = conn.execute(
            "SELECT * FROM thread_messages WHERE thread_id = ? AND id > ? ORDER BY id ASC",
            (thread_id, afterId),
        ).fetchall()
    else:
        msgs = conn.execute(
            "SELECT * FROM thread_messages WHERE thread_id = ? ORDER BY id ASC",
            (thread_id,),
        ).fetchall()
    max_row = conn.execute("SELECT COALESCE(MAX(id), 0) AS mid FROM thread_messages WHERE thread_id = ?", (thread_id,)).fetchone()
    last_id = int(max_row["mid"] or 0) if max_row else 0

    data = _serialize_thread_row(conn, row, user["id"])
    data["logs"] = [_serialize_msg(m, user["id"]) for m in msgs]
    data["lastId"] = last_id
    return {"thread": data, "unreadTotal": _unread_total(conn, user["id"])}


def _ensure_inquiry_thread(conn, buyer_id: str, item_row, msg_text: str):
    now = int(time.time())
    existing = conn.execute(
        "SELECT * FROM threads WHERE item_id = ? AND buyer_id = ? AND seller_id = ?",
        (item_row["id"], buyer_id, item_row["seller_id"]),
    ).fetchone()
    if existing:
        tid = existing["id"]
        conn.execute(
            "UPDATE threads SET last_text = ?, unread_seller = unread_seller + 1, updated_ts = ? WHERE id = ?",
            (msg_text, now, tid),
        )
    else:
        tid = "t_" + uuid.uuid4().hex[:10]
        conn.execute(
            """
            INSERT INTO threads (id, item_id, buyer_id, seller_id, is_system, last_text, last_time, unread_buyer, unread_seller, updated_ts)
            VALUES (?, ?, ?, ?, 0, ?, '刚刚', 0, 1, ?)
            """,
            (tid, item_row["id"], buyer_id, item_row["seller_id"], msg_text, now),
        )
    conn.execute(
        "INSERT INTO thread_messages (thread_id, sender_id, text, image_url, created_at) VALUES (?, ?, ?, '', ?)",
        (tid, buyer_id, msg_text, now),
    )

    seller = conn.execute("SELECT * FROM users WHERE id = ?", (item_row["seller_id"],)).fetchone()
    if seller and seller["is_seed"]:
        reply = _seed_auto_reply(seller["name"], seller["campus"], False, msg_text)
        conn.execute(
            "INSERT INTO thread_messages (thread_id, sender_id, text, image_url, created_at) VALUES (?, ?, ?, '', ?)",
            (tid, seller["id"], reply, now + 1),
        )
        conn.execute(
            "UPDATE threads SET last_text = ?, unread_buyer = 0, unread_seller = 0, updated_ts = ? WHERE id = ?",
            (reply, now + 1, tid),
        )
    conn.commit()
    return tid


@app.post("/api/threads/inquiry")
def start_inquiry(
    body: InquiryBody,
    request: Request,
    background_tasks: BackgroundTasks,
    user=Depends(require_edu_verified),
    conn=Depends(get_db),
):
    item = conn.execute("SELECT * FROM items WHERE id = ?", (body.itemId,)).fetchone()
    if not item:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    if item["seller_id"] == user["id"]:
        raise ApiError(400, "SELF_ITEM", "不能对自己的商品发起咨询")
    if _is_blocked_pair(conn, user["id"], item["seller_id"]):
        raise ApiError(403, "USER_BLOCKED", "当前无法与该用户发起对话")

    msg_text = (body.text or "").strip() or f"你好，我对「{item['title']}」感兴趣，请问还在吗？"
    _assert_clean_content(msg_text)
    tid = _ensure_inquiry_thread(conn, user["id"], item, msg_text)
    row = conn.execute("SELECT * FROM threads WHERE id = ?", (tid,)).fetchone()
    seller = conn.execute("SELECT * FROM users WHERE id = ?", (item["seller_id"],)).fetchone()
    base = _base_url(request)
    _queue_user_email(
        background_tasks,
        seller,
        subject=f"【理淘 Litao】{user['name']} 咨询了你的闲置商品",
        heading=f"同学「{user['name']}」向你发起商品咨询",
        lines=[
            f"咨询商品：{item['title']}（¥{item['price']}）",
            f"对方留言：{msg_text}",
            f"咨询校区：{user['campus']}",
        ],
        cta_label="打开会话回复",
        cta_url=f"{base}/chat.html?tid={tid}" if base else "",
        cooldown_key=f"chat:{tid}:{item['seller_id']}",
    )
    return {"ok": True, "thread": _serialize_thread_row(conn, row, user["id"])}


@app.post("/api/threads/{thread_id}/messages")
def send_chat_message(
    thread_id: str,
    body: ChatSendBody,
    request: Request,
    background_tasks: BackgroundTasks,
    user=Depends(require_edu_verified),
    conn=Depends(get_db),
):
    row = conn.execute("SELECT * FROM threads WHERE id = ?", (thread_id,)).fetchone()
    if not row or (row["buyer_id"] != user["id"] and row["seller_id"] != user["id"]):
        raise ApiError(404, "THREAD_NOT_FOUND", "会话不存在")

    is_buyer = row["buyer_id"] == user["id"]
    partner_id = row["seller_id"] if is_buyer else row["buyer_id"]
    if not row["is_system"] and _is_blocked_pair(conn, user["id"], partner_id):
        raise ApiError(403, "USER_BLOCKED", "双方存在拉黑关系，无法发送消息")

    text = (body.text or "").strip()
    img_url = (body.imageUrl or "").strip()
    if img_url and (not img_url.startswith("uploads/") or ".." in img_url):
        raise ApiError(400, "INVALID_IMAGE", "无效的聊天图片路径")
    if not text and not img_url:
        raise ApiError(400, "EMPTY_MESSAGE", "消息内容不能为空")
    _assert_clean_content(text)

    now = int(time.time())
    conn.execute(
        "INSERT INTO thread_messages (thread_id, sender_id, text, image_url, created_at) VALUES (?, ?, ?, ?, ?)",
        (thread_id, user["id"], text, img_url, now),
    )

    last_text = text if text else "[图片]"
    last_ts = now
    unread_buyer = 0 if is_buyer else int(row["unread_buyer"]) + 1
    unread_seller = int(row["unread_seller"]) + 1 if is_buyer else 0

    partner = conn.execute("SELECT * FROM users WHERE id = ?", (partner_id,)).fetchone()
    if partner and partner["is_seed"]:
        reply = _seed_auto_reply(partner["name"], partner["campus"], bool(row["is_system"]), text or "图片")
        conn.execute(
            "INSERT INTO thread_messages (thread_id, sender_id, text, image_url, created_at) VALUES (?, ?, ?, '', ?)",
            (thread_id, partner["id"], reply, now + 1),
        )
        last_text = reply
        last_ts = now + 1
        unread_buyer = 0
        unread_seller = 0

    conn.execute(
        "UPDATE threads SET last_text = ?, unread_buyer = ?, unread_seller = ?, updated_ts = ? WHERE id = ?",
        (last_text, unread_buyer, unread_seller, last_ts, thread_id),
    )
    conn.commit()

    if partner and not partner["is_seed"]:
        base = _base_url(request)
        _queue_user_email(
            background_tasks,
            partner,
            subject=f"【理淘 Litao】收到 {user['name']} 的新消息",
            heading=f"来自「{user['name']}」的校内私信提醒",
            lines=[
                f"消息内容：{text if text else '[对方发送了一张图片]'}",
                f"发送时间：刚刚（15 分钟内同一会话不重复发信）",
            ],
            cta_label="回复 TA 的消息",
            cta_url=f"{base}/chat.html?tid={thread_id}" if base else "",
            cooldown_key=f"chat:{thread_id}:{partner_id}",
        )

    msgs = conn.execute(
        "SELECT * FROM thread_messages WHERE thread_id = ? ORDER BY id ASC", (thread_id,)
    ).fetchall()
    last_id = int(msgs[-1]["id"]) if msgs else 0
    return {
        "ok": True,
        "lastId": last_id,
        "logs": [_serialize_msg(m, user["id"]) for m in msgs],
    }


# ---------- Meetup Trade Orders & Reviews ----------

@app.get("/api/orders")
def list_orders(user=Depends(require_user), conn=Depends(get_db)):
    rows = conn.execute(
        """
        SELECT o.*, i.title, i.images_json, i.ph,
               b.name AS buyer_name, s.name AS seller_name,
               rv.rating AS my_rating
        FROM orders o
        JOIN items i ON i.id = o.item_id
        JOIN users b ON b.id = o.buyer_id
        JOIN users s ON s.id = o.seller_id
        LEFT JOIN reviews rv ON rv.order_id = o.id AND rv.reviewer_id = ?
        WHERE o.buyer_id = ? OR o.seller_id = ?
        ORDER BY o.updated_at DESC
        """,
        (user["id"], user["id"], user["id"]),
    ).fetchall()
    out = []
    for r in rows:
        try:
            imgs = json.loads(r["images_json"]) or [r["ph"]]
        except Exception:
            imgs = [r["ph"]]
        is_buyer = r["buyer_id"] == user["id"]
        my_rating = int(r["my_rating"]) if r["my_rating"] is not None else None
        out.append(
            {
                "id": r["id"],
                "itemId": r["item_id"],
                "title": r["title"],
                "cover": imgs[0],
                "ph": r["ph"],
                "price": int(r["price"]) if float(r["price"]).is_integer() else round(float(r["price"]), 2),
                "campus": r["campus"],
                "meetupNote": r["meetup_note"],
                "status": r["status"],
                "role": "buyer" if is_buyer else "seller",
                "partnerId": r["seller_id"] if is_buyer else r["buyer_id"],
                "partnerName": r["seller_name"] if is_buyer else r["buyer_name"],
                "myReviewed": my_rating is not None,
                "myRating": my_rating,
                "createTime": _format_ts(int(r["created_at"])),
            }
        )
    return {"orders": out}


@app.post("/api/orders")
def create_order(
    body: CreateOrderBody,
    request: Request,
    background_tasks: BackgroundTasks,
    user=Depends(require_edu_verified),
    conn=Depends(get_db),
):
    item = conn.execute(
        """
        SELECT i.*, u.campus AS seller_campus, u.name AS seller_name
        FROM items i JOIN users u ON u.id = i.seller_id WHERE i.id = ?
        """,
        (body.itemId,),
    ).fetchone()
    if not item:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    if item["seller_id"] == user["id"]:
        raise ApiError(400, "SELF_ORDER", "不能购买自己发布的商品")
    if _is_blocked_pair(conn, user["id"], item["seller_id"]):
        raise ApiError(403, "USER_BLOCKED", "当前无法与该卖家发起交易")
    if item["status"] != "在售":
        raise ApiError(409, "ITEM_UNAVAILABLE", f"该商品当前状态为「{item['status']}」，暂不可下单")

    campus = body.campus if (body.campus in CAMPUSES) else item["seller_campus"]
    note = (body.meetupNote or "").strip()[:120] or f"校内当面验货交接（{campus}）"
    _assert_clean_content(note)
    oid = "o_" + uuid.uuid4().hex[:10]
    now = int(time.time())

    conn.execute(
        """
        INSERT INTO orders (id, item_id, buyer_id, seller_id, price, campus, meetup_note, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, '待面交', ?, ?)
        """,
        (oid, item["id"], user["id"], item["seller_id"], item["price"], campus, note, now, now),
    )
    conn.execute("UPDATE items SET status = '已预订' WHERE id = ?", (item["id"],))
    conn.commit()
    _ensure_inquiry_thread(conn, user["id"], item, f"我已发起交易预约（{campus}）：{note}")

    seller_row = conn.execute("SELECT * FROM users WHERE id = ?", (item["seller_id"],)).fetchone()
    base = _base_url(request)
    _queue_user_email(
        background_tasks,
        seller_row,
        subject=f"【理淘 Litao】有人预约购买你的「{item['title']}」",
        heading="收到新的校内面交预约订单",
        lines=[
            f"商品名称：{item['title']}",
            f"预约价格：¥{item['price']}",
            f"买家同学：{user['name']}（{campus}）",
            f"面交备注：{note}",
        ],
        cta_label="打开订单管理",
        cta_url=f"{base}/orders.html" if base else "",
    )
    return {"ok": True, "orderId": oid}


@app.patch("/api/orders/{order_id}")
def update_order(
    order_id: str,
    body: UpdateOrderBody,
    request: Request,
    background_tasks: BackgroundTasks,
    user=Depends(require_edu_verified),
    conn=Depends(get_db),
):
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not order or (order["buyer_id"] != user["id"] and order["seller_id"] != user["id"]):
        raise ApiError(404, "ORDER_NOT_FOUND", "交易单不存在")
    if order["status"] != "待面交":
        raise ApiError(400, "ORDER_CLOSED", "该交易单已结束")

    item_row = conn.execute("SELECT title, price FROM items WHERE id = ?", (order["item_id"],)).fetchone()
    item_title = item_row["title"] if item_row else order["item_id"]
    now = int(time.time())
    if body.action == "complete":
        if order["buyer_id"] != user["id"]:
            raise ApiError(403, "BUYER_ONLY_COMPLETE", "为保障交易安全，需由买家当面验货后点击确认成交")
        conn.execute("UPDATE orders SET status = '已完成', updated_at = ? WHERE id = ?", (now, order_id))
        conn.execute("UPDATE items SET status = '已售出' WHERE id = ?", (order["item_id"],))
        new_status = "已完成"
    elif body.action == "cancel":
        conn.execute("UPDATE orders SET status = '已取消', updated_at = ? WHERE id = ?", (now, order_id))
        conn.execute("UPDATE items SET status = '在售' WHERE id = ? AND status = '已预订'", (order["item_id"],))
        new_status = "已取消"
    else:
        raise ApiError(400, "INVALID_ACTION", "不支持的操作")
    conn.commit()

    partner_id = order["seller_id"] if order["buyer_id"] == user["id"] else order["buyer_id"]
    partner_row = conn.execute("SELECT * FROM users WHERE id = ?", (partner_id,)).fetchone()
    base = _base_url(request)
    if new_status == "已完成":
        _queue_user_email(
            background_tasks,
            partner_row,
            subject=f"【理淘 Litao】「{item_title}」买家已确认成交",
            heading="交易已完成，欢迎互相评价",
            lines=[
                f"商品名称：{item_title}",
                f"确认买家：{user['name']}",
                "交易单状态已更新为「已完成」，快去给对方写一条评价吧。",
            ],
            cta_label="前往互评",
            cta_url=f"{base}/orders.html" if base else "",
        )
    else:
        _queue_user_email(
            background_tasks,
            partner_row,
            subject=f"【理淘 Litao】「{item_title}」面交预约已取消",
            heading="对方已取消本次交易预约",
            lines=[
                f"商品名称：{item_title}",
                f"操作同学：{user['name']}",
                "商品已自动恢复为「在售」状态。",
            ],
            cta_label="查看我的交易",
            cta_url=f"{base}/orders.html" if base else "",
        )
    return {"ok": True, "status": new_status}


@app.post("/api/orders/{order_id}/review")
def create_review(order_id: str, body: CreateReviewBody, user=Depends(require_edu_verified), conn=Depends(get_db)):
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not order or (order["buyer_id"] != user["id"] and order["seller_id"] != user["id"]):
        raise ApiError(404, "ORDER_NOT_FOUND", "交易单不存在")
    if order["status"] != "已完成":
        raise ApiError(400, "ORDER_NOT_COMPLETED", "仅已完成的交易可进行互评")

    exists = conn.execute(
        "SELECT id FROM reviews WHERE order_id = ? AND reviewer_id = ?",
        (order_id, user["id"]),
    ).fetchone()
    if exists:
        raise ApiError(409, "ALREADY_REVIEWED", "您已评价过这笔交易")

    comment = (body.comment or "").strip()
    _assert_clean_content(comment)
    reviewee_id = order["seller_id"] if order["buyer_id"] == user["id"] else order["buyer_id"]
    rid = "rv_" + uuid.uuid4().hex[:10]
    now = int(time.time())
    conn.execute(
        """
        INSERT INTO reviews (id, order_id, reviewer_id, reviewee_id, rating, comment, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (rid, order_id, user["id"], reviewee_id, body.rating, comment, now),
    )
    conn.commit()
    return {"ok": True, "reviewId": rid}


# ---------- Reports & Blocks ----------

@app.post("/api/reports")
def create_report(body: CreateReportBody, user=Depends(require_user), conn=Depends(get_db)):
    _check_rate_limit(f"report:{user['id']}", limit=10, window_sec=600)
    if body.targetType not in {"item", "user"}:
        raise ApiError(400, "INVALID_TARGET", "不支持的举报类型")
    if body.targetType == "item":
        found = conn.execute("SELECT id FROM items WHERE id = ?", (body.targetId,)).fetchone()
    else:
        found = conn.execute("SELECT id FROM users WHERE id = ?", (body.targetId,)).fetchone()
    if not found:
        raise ApiError(404, "TARGET_NOT_FOUND", "举报对象不存在")

    reason = body.reason.strip()
    if not reason:
        raise ApiError(400, "INVALID_REASON", "请选择举报原因")
    rid = "rp_" + uuid.uuid4().hex[:10]
    conn.execute(
        """
        INSERT INTO reports (id, reporter_id, target_type, target_id, reason, detail, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, '待处理', ?)
        """,
        (rid, user["id"], body.targetType, body.targetId, reason, (body.detail or "").strip(), int(time.time())),
    )
    conn.commit()
    return {"ok": True, "reportId": rid, "message": "已收到举报，平台将尽快核实处理"}


@app.get("/api/blocks")
def list_blocks(user=Depends(require_user), conn=Depends(get_db)):
    rows = conn.execute(
        """
        SELECT b.created_at, u.id, u.name, u.campus, u.avatar_url
        FROM blocks b
        JOIN users u ON u.id = b.blocked_id
        WHERE b.blocker_id = ?
        ORDER BY b.created_at DESC
        """,
        (user["id"],),
    ).fetchall()
    return {
        "blocks": [
            {
                "id": r["id"],
                "name": r["name"],
                "campus": r["campus"],
                "avatar": r["name"][0] if r["name"] else "友",
                "avatarUrl": r["avatar_url"] or "",
                "time": _format_ts(int(r["created_at"])),
            }
            for r in rows
        ]
    }


@app.post("/api/blocks/{target_id}/toggle")
def toggle_block(target_id: str, user=Depends(require_user), conn=Depends(get_db)):
    if target_id == user["id"] or target_id == "sys":
        raise ApiError(400, "INVALID_TARGET", "无法拉黑当前对象")
    exists = conn.execute("SELECT id FROM users WHERE id = ?", (target_id,)).fetchone()
    if not exists:
        raise ApiError(404, "USER_NOT_FOUND", "用户不存在")
    cur = conn.execute(
        "SELECT 1 FROM blocks WHERE blocker_id = ? AND blocked_id = ?",
        (user["id"], target_id),
    ).fetchone()
    if cur:
        conn.execute("DELETE FROM blocks WHERE blocker_id = ? AND blocked_id = ?", (user["id"], target_id))
        blocked = False
    else:
        conn.execute(
            "INSERT INTO blocks (blocker_id, blocked_id, created_at) VALUES (?, ?, ?)",
            (user["id"], target_id, int(time.time())),
        )
        blocked = True
    conn.commit()
    return {"ok": True, "blocked": blocked}


# ---------- Admin Governance ----------

@app.get("/api/admin/overview")
def admin_overview(_admin=Depends(require_admin), conn=Depends(get_db)):
    seed_ids = [row[0] for row in SEED_ITEMS]
    placeholders = ",".join("?" for _ in seed_ids)
    return {
        "userCount": int(conn.execute("SELECT COUNT(*) FROM users WHERE is_seed = 0").fetchone()[0]),
        "eduVerifiedCount": int(conn.execute("SELECT COUNT(*) FROM users WHERE is_seed = 0 AND edu_verified = 1").fetchone()[0]),
        "bannedCount": int(conn.execute("SELECT COUNT(*) FROM users WHERE is_seed = 0 AND is_banned = 1").fetchone()[0]),
        "activeItemCount": int(conn.execute("SELECT COUNT(*) FROM items WHERE status = '在售'").fetchone()[0]),
        "pendingReportCount": int(conn.execute("SELECT COUNT(*) FROM reports WHERE status = '待处理'").fetchone()[0]),
        "completedOrderCount": int(conn.execute("SELECT COUNT(*) FROM orders WHERE status = '已完成'").fetchone()[0]),
        "seedItemCount": int(conn.execute(f"SELECT COUNT(*) FROM items WHERE id IN ({placeholders})", seed_ids).fetchone()[0]),
    }


@app.get("/api/admin/reports")
def admin_list_reports(status: str = "待处理", _admin=Depends(require_admin), conn=Depends(get_db)):
    where = ""
    params: list = []
    if status and status != "全部":
        where = "WHERE r.status = ?"
        params.append(status)
    rows = conn.execute(
        f"""
        SELECT r.*, rep.name AS reporter_name, rep.email AS reporter_email
        FROM reports r
        LEFT JOIN users rep ON rep.id = r.reporter_id
        {where}
        ORDER BY r.created_at DESC
        LIMIT 100
        """,
        params,
    ).fetchall()

    out = []
    for r in rows:
        target_label = r["target_id"]
        target_status = ""
        target_owner_id = ""
        if r["target_type"] == "item":
            it = conn.execute("SELECT title, status, seller_id FROM items WHERE id = ?", (r["target_id"],)).fetchone()
            if it:
                target_label = it["title"]
                target_status = it["status"]
                target_owner_id = it["seller_id"]
            else:
                target_status = "已删除"
        else:
            u = conn.execute("SELECT name, is_banned FROM users WHERE id = ?", (r["target_id"],)).fetchone()
            if u:
                target_label = u["name"]
                target_status = "已封禁" if u["is_banned"] else "正常"
                target_owner_id = r["target_id"]
            else:
                target_status = "已注销"
        out.append(
            {
                "id": r["id"],
                "targetType": r["target_type"],
                "targetId": r["target_id"],
                "targetLabel": target_label,
                "targetStatus": target_status,
                "targetOwnerId": target_owner_id,
                "reason": r["reason"],
                "detail": r["detail"],
                "status": r["status"],
                "reporterName": r["reporter_name"] or "匿名",
                "handledNote": r["handled_note"] or "",
                "time": _format_ts(int(r["created_at"])),
            }
        )
    return {"reports": out}


@app.post("/api/admin/reports/{report_id}/handle")
def admin_handle_report(report_id: str, body: AdminReportActionBody, admin=Depends(require_admin), conn=Depends(get_db)):
    rep = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    if not rep:
        raise ApiError(404, "REPORT_NOT_FOUND", "举报记录不存在")

    now = int(time.time())
    note = body.note.strip()
    if body.action == "dismiss":
        new_status = "已驳回"
    elif body.action == "takedown_item":
        if rep["target_type"] != "item":
            raise ApiError(400, "INVALID_ACTION", "该举报对象不是商品")
        conn.execute("UPDATE items SET status = '已下架' WHERE id = ?", (rep["target_id"],))
        new_status = "已下架商品"
    elif body.action == "ban_user":
        target_uid = rep["target_id"]
        if rep["target_type"] == "item":
            it = conn.execute("SELECT seller_id FROM items WHERE id = ?", (rep["target_id"],)).fetchone()
            target_uid = it["seller_id"] if it else ""
        if not target_uid or target_uid == admin["id"]:
            raise ApiError(400, "INVALID_TARGET", "无法封禁该账号")
        target_u = conn.execute("SELECT * FROM users WHERE id = ?", (target_uid,)).fetchone()
        if not target_u or _is_admin(target_u):
            raise ApiError(400, "INVALID_TARGET", "不能封禁不存在的账号或管理员账号")
        ban_msg = note or f"举报核实违规：{rep['reason']}"
        conn.execute(
            "UPDATE users SET is_banned = 1, ban_reason = ?, token_version = COALESCE(token_version, 1) + 1 WHERE id = ?",
            (ban_msg, target_uid),
        )
        conn.execute("UPDATE items SET status = '已下架' WHERE seller_id = ? AND status = '在售'", (target_uid,))
        new_status = "已封禁用户"
    else:
        raise ApiError(400, "INVALID_ACTION", "不支持的处理动作")

    conn.execute(
        "UPDATE reports SET status = ?, handled_by = ?, handled_note = ?, handled_at = ? WHERE id = ?",
        (new_status, admin["id"], note, now, report_id),
    )
    conn.commit()
    return {"ok": True, "status": new_status}


@app.get("/api/admin/users")
def admin_list_users(q: str = "", _admin=Depends(require_admin), conn=Depends(get_db)):
    where = "WHERE is_seed = 0"
    params: list = []
    kw = (q or "").strip().lower()
    if kw:
        like = f"%{kw}%"
        where += " AND (LOWER(name) LIKE ? OR LOWER(email) LIKE ? OR LOWER(COALESCE(edu_email, '')) LIKE ?)"
        params.extend([like, like, like])
    rows = conn.execute(
        f"SELECT * FROM users {where} ORDER BY created_at DESC LIMIT 80",
        params,
    ).fetchall()
    return {
        "users": [
            {
                "id": u["id"],
                "name": u["name"],
                "emailMasked": mask_email(u["email"]),
                "eduEmailMasked": mask_email(u["edu_email"]) if u["edu_email"] else None,
                "eduVerified": bool(u["edu_verified"]),
                "campus": u["campus"],
                "isBanned": bool(u["is_banned"]),
                "banReason": u["ban_reason"] or "",
                "isAdmin": _is_admin(u),
                "time": _format_ts(int(u["created_at"])),
            }
            for u in rows
        ]
    }


@app.post("/api/admin/users/{user_id}/ban")
def admin_ban_user(user_id: str, body: AdminBanBody, admin=Depends(require_admin), conn=Depends(get_db)):
    if user_id == admin["id"]:
        raise ApiError(400, "SELF_ACTION", "不能对自己执行封禁操作")
    target = conn.execute("SELECT * FROM users WHERE id = ? AND is_seed = 0", (user_id,)).fetchone()
    if not target:
        raise ApiError(404, "USER_NOT_FOUND", "用户不存在")
    if _is_admin(target):
        raise ApiError(400, "ADMIN_PROTECTED", "不能封禁其他管理员账号")

    if body.banned:
        reason = body.reason.strip() or "违反校园二手交易规范"
        conn.execute(
            "UPDATE users SET is_banned = 1, ban_reason = ?, token_version = COALESCE(token_version, 1) + 1 WHERE id = ?",
            (reason, user_id),
        )
        conn.execute("UPDATE items SET status = '已下架' WHERE seller_id = ? AND status = '在售'", (user_id,))
    else:
        conn.execute("UPDATE users SET is_banned = 0, ban_reason = '' WHERE id = ?", (user_id,))
    conn.commit()
    return {"ok": True, "banned": bool(body.banned)}


@app.get("/api/admin/items")
def admin_list_items(q: str = "", status: str = "", _admin=Depends(require_admin), conn=Depends(get_db)):
    where = ["1=1"]
    params: list = []
    if status and status != "全部":
        where.append("i.status = ?")
        params.append(status)
    kw = (q or "").strip().lower()
    if kw:
        like = f"%{kw}%"
        where.append("(LOWER(i.title) LIKE ? OR LOWER(u.name) LIKE ?)")
        params.extend([like, like])
    rows = conn.execute(
        f"{ITEM_SELECT_SQL} WHERE {' AND '.join(where)} ORDER BY i.created_ts DESC LIMIT 80",
        params,
    ).fetchall()
    return {"items": [_serialize_item(r, _admin["id"]) for r in rows]}


@app.post("/api/admin/items/{item_id}/takedown")
def admin_takedown_item(item_id: str, body: AdminItemTakedownBody, _admin=Depends(require_admin), conn=Depends(get_db)):
    if body.status not in {"在售", "已下架"}:
        raise ApiError(400, "INVALID_STATUS", "状态仅支持 在售 / 已下架")
    row = conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        raise ApiError(404, "ITEM_NOT_FOUND", "商品不存在")
    conn.execute("UPDATE items SET status = ? WHERE id = ?", (body.status, item_id))
    conn.commit()
    return {"ok": True, "status": body.status}


@app.post("/api/admin/purge-seed")
def admin_purge_seed(_admin=Depends(require_admin), conn=Depends(get_db)):
    seed_ids = [row[0] for row in SEED_ITEMS]
    placeholders = ",".join("?" for _ in seed_ids)
    cur = conn.execute(f"DELETE FROM items WHERE id IN ({placeholders})", seed_ids)
    conn.commit()
    return {"ok": True, "deletedCount": cur.rowcount}


# ---------- App Release Version ----------

@app.get("/api/app/version")
def get_app_version(response: Response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    info = get_app_version_info()
    apk_path = DOWNLOADS_DIR / "litao-njust.apk"
    return {**info, "apkAvailable": apk_path.is_file()}


# ---------- Demo Reset ----------

@app.post("/api/dev/reset-seed")
def dev_reset_seed(conn=Depends(get_db)):
    if not get_runtime_flags()["enable_dev_endpoints"]:
        raise ApiError(403, "DEV_DISABLED", "当前环境已关闭演示重置接口")
    reset_seed_items(conn)
    return {"ok": True, "message": "已恢复示例商品初始在售状态"}


# ---------- Static Hosting ----------

@app.get("/")
def root_redirect():
    return RedirectResponse(url="/home.html")


app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/downloads", StaticFiles(directory=str(DOWNLOADS_DIR)), name="downloads")
app.mount("/", StaticFiles(directory=str(DESIGN_DIR), html=True), name="design")
