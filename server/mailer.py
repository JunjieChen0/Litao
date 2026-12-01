import smtplib
from email.headerregistry import Address
from email.message import EmailMessage
from html import escape

from .config import get_smtp_config


def _send_smtp_mail(cfg: dict, to_email: str, subject: str, plain: str, html: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    if "@" in cfg["user"]:
        local, domain = cfg["user"].split("@", 1)
        msg["From"] = Address(display_name=cfg["from_name"], username=local, domain=domain)
    else:
        msg["From"] = cfg["user"]
    msg["To"] = to_email
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")

    try:
        if cfg["use_ssl"] or cfg["port"] == 465:
            with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=15) as server:
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as server:
                server.starttls()
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise RuntimeError("SMTP 登录认证失败：请确认填写的是邮箱「授权码」而非登录密码，且发信账号开启了 SMTP 服务") from exc
    except TimeoutError as exc:
        raise RuntimeError("连接 SMTP 邮件服务器超时，请检查网络或端口（SSL 通常为 465）") from exc


def send_verification_email(to_email: str, code: str, purpose: str) -> dict:
    cfg = get_smtp_config()
    if purpose == "edu_bind":
        subject = "【理淘 Litao】南理工教育邮箱认证验证码"
        heading = "南京理工大学教育邮箱认证"
        tip = "完成此验证后，即可关联您的 @njust.edu.cn 校园身份并解锁发布闲置、联系卖家及发起交易。"
    elif purpose == "reset_password":
        subject = "【理淘 Litao】账号密码重置验证码"
        heading = "理淘账号密码重置"
        tip = "您正在重置理淘账号的登录密码，如非本人操作请忽略此邮件并注意账号安全。"
    else:
        subject = "【理淘 Litao】账号注册邮箱验证码"
        heading = "理淘账号邮箱注册"
        tip = "请将下方验证码填入注册页面。注册完成后，需关联 @njust.edu.cn 教育邮箱方可进行交易。"

    plain = (
        f"{heading}\n\n"
        f"您的验证码为：{code}\n"
        f"验证码 5 分钟内有效，请勿泄露给他人。\n\n"
        f"{tip}\n"
        f"—— 理淘（Litao）· 南理工校园二手交易平台"
    )

    html = f"""
    <div style="font-family:'PingFang SC','Microsoft YaHei',sans-serif;max-width:480px;margin:24px auto;
      background:#FAF8FC;border:1px solid #EBE5F0;border-radius:16px;overflow:hidden;color:#1F1726;">
      <div style="background:linear-gradient(135deg,#531861,#7A288A);padding:20px 24px;color:#fff;">
        <div style="font-size:18px;font-weight:700;letter-spacing:1px;">理淘 · Litao</div>
        <div style="font-size:12px;opacity:.85;margin-top:4px;">南京理工大学校园二手交易平台</div>
      </div>
      <div style="padding:24px;">
        <h2 style="margin:0 0 12px;font-size:17px;color:#531861;">{escape(heading)}</h2>
        <p style="margin:0 0 16px;font-size:14px;line-height:1.6;color:#52465E;">{escape(tip)}</p>
        <div style="background:#F3E9F7;border:1px dashed #7A288A;border-radius:12px;padding:16px;
          text-align:center;margin:16px 0;">
          <div style="font-size:12px;color:#6B6076;margin-bottom:6px;">一次性邮箱验证码（5 分钟内有效）</div>
          <div style="font-size:30px;font-weight:700;letter-spacing:6px;color:#531861;font-family:monospace;">{escape(code)}</div>
        </div>
        <p style="margin:16px 0 0;font-size:12px;color:#857992;">如非本人操作，请忽略此邮件。</p>
      </div>
    </div>
    """

    if not cfg["enabled"]:
        if cfg["strict"]:
            raise RuntimeError("未配置有效 SMTP 发信参数，请先填写根目录 .env 文件")
        print("=" * 60)
        print(f"[DEV MAIL] Purpose={purpose} | To={to_email} | Code={code}")
        print("=" * 60, flush=True)
        return {"sent": True, "devMode": True, "devCode": code}

    _send_smtp_mail(cfg, to_email, subject, plain, html)
    return {"sent": True, "devMode": False}


def send_notification_email(
    to_email: str,
    subject: str,
    heading: str,
    summary_lines: list[str],
    action_label: str = "打开理淘查看详情",
    action_url: str = "",
) -> None:
    """Best-effort offline notification email; never raises into request handlers."""
    cfg = get_smtp_config()
    if not cfg["enabled"]:
        print(f"[DEV NOTIFY] To={to_email} | {subject} | {' / '.join(summary_lines)}", flush=True)
        return

    body_lines = "\n".join(f"· {line}" for line in summary_lines if line)
    plain = (
        f"{heading}\n\n"
        f"{body_lines}\n\n"
        + (f"{action_label}: {action_url}\n\n" if action_url else "")
        + "—— 理淘（Litao）· 可在 App 设置页关闭新消息邮件提醒"
    )
    rows_html = "".join(
        f'<div style="padding:6px 0;font-size:14px;color:#1F1726;border-bottom:1px dashed #EBE5F0;">{escape(line)}</div>'
        for line in summary_lines
        if line
    )
    cta_html = (
        f'<div style="margin-top:18px;text-align:center;">'
        f'<a href="{escape(action_url)}" style="display:inline-block;padding:11px 22px;border-radius:999px;'
        f'background:#7A288A;color:#fff;font-size:14px;font-weight:600;text-decoration:none;">{escape(action_label)}</a></div>'
        if action_url
        else ""
    )
    html = f"""
    <div style="font-family:'PingFang SC','Microsoft YaHei',sans-serif;max-width:480px;margin:24px auto;
      background:#FAF8FC;border:1px solid #EBE5F0;border-radius:16px;overflow:hidden;color:#1F1726;">
      <div style="background:linear-gradient(135deg,#531861,#7A288A);padding:18px 24px;color:#fff;">
        <div style="font-size:17px;font-weight:700;">理淘 · Litao</div>
        <div style="font-size:12px;opacity:.85;margin-top:3px;">校园交易即时离线提醒</div>
      </div>
      <div style="padding:22px 24px;">
        <h2 style="margin:0 0 12px;font-size:17px;color:#531861;">{escape(heading)}</h2>
        <div style="background:#FFFFFF;border:1px solid #EBE5F0;border-radius:12px;padding:10px 14px;">
          {rows_html}
        </div>
        {cta_html}
        <p style="margin:16px 0 0;font-size:12px;color:#857992;">如不想再接收离线提醒邮件，可在理淘「设置 → 新消息提醒」中关闭。</p>
      </div>
    </div>
    """
    try:
        _send_smtp_mail(cfg, to_email, subject, plain, html)
    except Exception as exc:
        print(f"[NOTIFY ERR] To={to_email} | {exc}", flush=True)
