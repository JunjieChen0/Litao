"""快速测试真实 SMTP 发信：
用法：python server/test_smtp.py 收件人@njust.edu.cn
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.config import get_smtp_config
from server.mailer import send_verification_email


def main():
    if len(sys.argv) < 2:
        print("用法: python server/test_smtp.py <收件邮箱>")
        sys.exit(1)
    to_email = sys.argv[1].strip()
    cfg = get_smtp_config()
    if not cfg["enabled"]:
        print("当前 .env 尚未填写有效的 SMTP_HOST / SMTP_USER / SMTP_PASS。")
        print("请先打开根目录 .env 填入你的 QQ/163 邮箱及 SMTP 授权码后再试。")
        sys.exit(2)
    print(f"正在通过 {cfg['host']}:{cfg['port']} ({cfg['user']}) 向 {to_email} 发送测试验证码...")
    res = send_verification_email(to_email, "531953", "edu_bind")
    print("发送成功！结果:", res)


if __name__ == "__main__":
    main()
