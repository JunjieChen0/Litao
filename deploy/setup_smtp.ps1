param(
    # 云服务器的 SSH 地址，如 root@1.2.3.4 或 ~/.ssh/config 里的别名
    [string]$Server = ""
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot

Write-Host "================================================================" -ForegroundColor Magenta
Write-Host "  理淘（Litao）一键邮箱授权配置向导 (免手动改 .env)" -ForegroundColor Magenta
Write-Host "================================================================" -ForegroundColor Magenta
Write-Host ""
Write-Host "请选择发信邮箱类型："
Write-Host "  1) QQ 邮箱  (smtp.qq.com : 465 SSL，推荐)"
Write-Host "  2) 163 邮箱 (smtp.163.com : 465 SSL)"
Write-Host "  3) 自定义 SMTP 服务器"
$choice = Read-Host "请输入选项 [默认 1]"
if ([string]::IsNullOrWhiteSpace($choice)) { $choice = "1" }

switch ($choice.Trim()) {
    "1" { $smtpHost = "smtp.qq.com"; $smtpPort = "465"; $smtpSsl = "true" }
    "2" { $smtpHost = "smtp.163.com"; $smtpPort = "465"; $smtpSsl = "true" }
    "3" {
        $smtpHost = (Read-Host "SMTP 主机 (如 smtp.qq.com)").Trim()
        $smtpPort = (Read-Host "SMTP 端口 [465]").Trim()
        if ([string]::IsNullOrWhiteSpace($smtpPort)) { $smtpPort = "465" }
        $smtpSsl = (Read-Host "使用 SSL? (true/false) [true]").Trim()
        if ([string]::IsNullOrWhiteSpace($smtpSsl)) { $smtpSsl = "true" }
    }
    default { throw "无效选项：$choice" }
}

$smtpUser = (Read-Host "请输入发信邮箱地址 (例如 123456@qq.com)").Trim()
if ([string]::IsNullOrWhiteSpace($smtpUser)) { throw "发信邮箱不能为空" }

$secPass = Read-Host "请输入 16 位 SMTP 授权码 (输入不显示明文，自动去掉空格)" -AsSecureString
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPass)
try {
    $rawPass = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
} finally {
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}
$smtpPass = ($rawPass -replace "\s+", "")
if ([string]::IsNullOrWhiteSpace($smtpPass)) { throw "SMTP 授权码不能为空" }

$fromName = (Read-Host "发件人显示名称 [理淘 Litao]").Trim()
if ([string]::IsNullOrWhiteSpace($fromName)) { $fromName = "理淘 Litao" }

Write-Host ""
Write-Host "请选择要配置的目标环境："
Write-Host "  1) 仅配置阿里云服务器 [默认]"
Write-Host "  2) 同时配置阿里云服务器 + 本机 (e:\Litao\.env)"
Write-Host "  3) 仅配置本机 (e:\Litao\.env)"
$target = Read-Host "请输入选项 [默认 1]"
if ([string]::IsNullOrWhiteSpace($target)) { $target = "1" }
if ($target -ne "3" -and [string]::IsNullOrWhiteSpace($Server)) {
    $Server = (Read-Host "阿里云服务器 SSH 地址 (如 root@1.2.3.4)").Trim()
    if ([string]::IsNullOrWhiteSpace($Server)) { throw "服务器地址不能为空" }
}

$testTo = (Read-Host "测试收件邮箱 (推荐填你的 @njust.edu.cn，直接回车跳过发送测试)").Trim()

$payloadObj = @{
    host      = $smtpHost
    port      = $smtpPort
    use_ssl   = $smtpSsl
    user      = $smtpUser
    pass      = $smtpPass
    from_name = $fromName
    test_to   = $testTo
}
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$jsonPayload = $payloadObj | ConvertTo-Json -Compress

if ($target -eq "2" -or $target -eq "3") {
    Write-Host "`n==> 正在更新本机 $Root\.env ..." -ForegroundColor Cyan
    $env:LITAO_LOCAL_ROOT = $Root
    $env:LITAO_SMTP_JSON = $jsonPayload
    @'
import json, os
from pathlib import Path

root = Path(os.environ["LITAO_LOCAL_ROOT"])
env_path = root / ".env"
ex_path = root / ".env.example"
data = json.loads(os.environ["LITAO_SMTP_JSON"])

lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else (
    ex_path.read_text(encoding="utf-8").splitlines() if ex_path.exists() else []
)
updates = {
    "SMTP_HOST": data["host"],
    "SMTP_PORT": str(data["port"]),
    "SMTP_USE_SSL": str(data["use_ssl"]).lower(),
    "SMTP_USER": data["user"],
    "SMTP_PASS": "".join(str(data["pass"]).split()),
    "SMTP_FROM_NAME": data["from_name"],
}
seen = set()
out = []
for raw in lines:
    st = raw.strip()
    chk = st[1:].strip() if st.startswith("#") else st
    mk = chk.split("=", 1)[0].strip() if "=" in chk and chk.split("=", 1)[0].strip() in updates else None
    if mk:
        if mk not in seen:
            out.append(f"{mk}={updates[mk]}")
            seen.add(mk)
        continue
    out.append(raw)
for k, v in updates.items():
    if k not in seen:
        out.append(f"{k}={v}")
env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
print("LOCAL_ENV_UPDATED")
'@ | python -
    $env:LITAO_SMTP_JSON = $null
    if ($target -eq "3" -and -not [string]::IsNullOrWhiteSpace($testTo)) {
        Write-Host "==> 正在使用本机测试发送验证码邮件..." -ForegroundColor Cyan
        python "$Root\server\test_smtp.py" $testTo
    }
}

if ($target -eq "1" -or $target -eq "2") {
    Write-Host "`n==> 正在安全推送 SMTP 配置至 $Server ..." -ForegroundColor Cyan
    $jsonPayload | ssh $Server "sudo bash /opt/litao/deploy/setup_smtp.sh --stdin"
}

Write-Host "`n完成！`.env` 支持热读取，无需重启后端服务。" -ForegroundColor Green
