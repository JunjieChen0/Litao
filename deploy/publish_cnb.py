"""把 release APK 发布到 CNB 的 dist 分支，App 会从那里检查更新。

用法：
  1. 在 android/app/build.gradle.kts 里调大 versionCode / versionName
  2. cd android && gradlew.bat assembleRelease
  3. python deploy/publish_cnb.py "更新说明，可用 \\n 换行" [最低可用 versionCode]

低于“最低可用 versionCode”的旧版本会被强制更新，默认 1（不强制）。
推送使用本机 git 已保存的 cnb.cool 凭据，脚本不接触 token。
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = "https://cnb.cool/CJJJYY/Litao"
APK_NAME = "litao-njust.apk"
ROOT = Path(__file__).resolve().parent.parent
RELEASE_DIR = ROOT / "android/app/build/outputs/apk/release"

README = f"""# 理淘 Android 安装包

本分支由 `deploy/publish_cnb.py` 自动生成，App 从这里检查更新。

下载：{REPO}/-/git/raw/dist/{APK_NAME}
"""


def main() -> None:
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    notes = sys.argv[1].replace("\\n", "\n")
    min_code = int(sys.argv[2]) if len(sys.argv) == 3 else 1

    # 版本号取自编译产物，避免与 APK 实际版本不一致
    built = json.loads((RELEASE_DIR / "output-metadata.json").read_text("utf-8"))["elements"][0]
    apk = RELEASE_DIR / built["outputFile"]
    manifest = {
        "versionCode": built["versionCode"],
        "versionName": built["versionName"],
        "minVersionCode": min_code,
        "releaseNotes": notes,
        "size": apk.stat().st_size,
        "sha256": hashlib.sha256(apk.read_bytes()).hexdigest(),
    }
    if min_code > manifest["versionCode"]:
        sys.exit("最低可用 versionCode 不能大于本次发布的版本")

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copy2(apk, work / APK_NAME)
        (work / "update.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
        (work / "README.md").write_text(README, "utf-8")

        def git(*args: str) -> None:
            subprocess.run(["git", "-C", tmp, *args], check=True)

        git("init", "-q", "-b", "dist")
        git("add", "-A")
        git("commit", "-q", "-m", f"release: v{manifest['versionName']}")
        # dist 只保留最新一版，避免仓库随安装包不断变大
        git("push", "-f", f"{REPO}.git", "dist")

    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
