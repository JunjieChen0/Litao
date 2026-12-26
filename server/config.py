import os
import secrets
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DESIGN_DIR = ROOT_DIR / "design"
DATA_DIR = ROOT_DIR / "server" / "data"
UPLOADS_DIR = ROOT_DIR / "server" / "uploads"
DOWNLOADS_DIR = ROOT_DIR / "downloads"
DB_PATH = DATA_DIR / "litao.db"
ENV_PATH = ROOT_DIR / ".env"


def _parse_dotenv(path: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    if not path.exists():
        return parsed
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key:
            parsed[key] = val
    return parsed


for _k, _v in _parse_dotenv(ENV_PATH).items():
    if _k not in os.environ:
        os.environ[_k] = _v

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)


def _load_secret() -> str:
    env_sec = os.environ.get("APP_SECRET", "").strip()
    if env_sec and env_sec != "change-this-to-a-random-long-secret":
        return env_sec
    sec_file = DATA_DIR / ".secret"
    if sec_file.exists():
        saved = sec_file.read_text(encoding="utf-8").strip()
        if saved:
            return saved
    generated = secrets.token_hex(32)
    sec_file.write_text(generated, encoding="utf-8")
    return generated


APP_SECRET = _load_secret()
SESSION_COOKIE = "litao_session"
SESSION_TTL = 7 * 24 * 3600


def get_smtp_config() -> dict:
    """Dynamically read .env + environment so SMTP credentials take effect without restart."""
    file_vals = _parse_dotenv(ENV_PATH)

    def pick(name: str, default: str = "") -> str:
        val = file_vals.get(name, "").strip()
        if val:
            return val
        return os.environ.get(name, default).strip()

    host = pick("SMTP_HOST")
    port_raw = pick("SMTP_PORT", "465")
    try:
        port = int(port_raw)
    except ValueError:
        port = 465
    user = pick("SMTP_USER")
    password = pick("SMTP_PASS")
    from_name = pick("SMTP_FROM_NAME", "理淘 Litao")
    use_ssl = pick("SMTP_USE_SSL", "true").lower() in ("1", "true", "yes", "on")
    strict = pick("SMTP_STRICT", "false").lower() in ("1", "true", "yes", "on")

    # Treat obvious placeholder strings as unconfigured
    placeholders = {"your_qq@qq.com", "your_16_char_auth_code", "your_name@163.com", "your_auth_code"}
    enabled = bool(host and user and password and user not in placeholders and password not in placeholders)
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "from_name": from_name,
        "use_ssl": use_ssl,
        "strict": strict,
        "enabled": enabled,
    }


SMTP_ENABLED = get_smtp_config()["enabled"]


def get_runtime_flags() -> dict:
    """Dynamically read runtime feature/security switches from .env + env."""
    file_vals = _parse_dotenv(ENV_PATH)

    def pick_str(name: str, default: str = "") -> str:
        val = file_vals.get(name, "").strip()
        if val:
            return val
        return os.environ.get(name, default).strip()

    def pick_bool(name: str, default: str) -> bool:
        return pick_str(name, default).lower() in ("1", "true", "yes", "on")

    raw_admins = pick_str("ADMIN_EMAILS", "")
    admin_emails = {x.strip().lower() for x in raw_admins.split(",") if x.strip()}

    return {
        "enable_dev_endpoints": pick_bool("ENABLE_DEV_ENDPOINTS", "false"),
        "seed_demo_items": pick_bool("SEED_DEMO_ITEMS", "true"),
        "admin_emails": admin_emails,
    }


def get_app_version_info() -> dict:
    """Read Android APK release metadata dynamically from .env + env."""
    file_vals = _parse_dotenv(ENV_PATH)

    def pick_str(name: str, default: str = "") -> str:
        val = file_vals.get(name, "").strip()
        if val:
            return val
        return os.environ.get(name, default).strip()

    def pick_int(name: str, default: int) -> int:
        try:
            return int(pick_str(name, str(default)))
        except ValueError:
            return default

    return {
        "versionCode": pick_int("APP_LATEST_VERSION_CODE", 10),
        "versionName": pick_str("APP_LATEST_VERSION_NAME", "1.3.4"),
        "minVersionCode": pick_int("APP_MIN_VERSION_CODE", 1),
        "downloadUrl": pick_str("APP_DOWNLOAD_URL", "https://cnb.cool/CJJJYY/Litao/-/git/raw/dist/litao-njust.apk"),
        "releaseNotes": pick_str(
            "APP_RELEASE_NOTES",
            "网络断开时改为中文提示；被管理员下架的商品不能再自行上架；从 1.3.1 及更早版本更新需重新登录一次。",
        ),
    }
