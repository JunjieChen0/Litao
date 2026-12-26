# Litao

**理淘（Litao）· 南理工校园二手交易平台（全栈实装版）**

面向南京理工大学在校学生的校园二手交易平台，完整实现**邮箱注册登录 → 强制关联 `@njust.edu.cn` 教育邮箱认证 → 浏览 / 筛选 / 搜索 / 收藏 → 实拍图发布 → 买卖沟通 → 校内面交交易闭环**。

---

## 核心业务规则（服务端强制校验）

1. **常用邮箱注册登录**（`auth.html`）：支持任意常用邮箱（QQ / 163 / Gmail 等）接收 6 位验证码完成注册登录（密码使用 `scrypt` 加盐哈希存储，`HttpOnly` 签名 Cookie 会话）。
2. **必须关联南理工教育邮箱**（`verify-edu.html`）：使用非 `@njust.edu.cn` 邮箱注册的账号，仅可浏览、搜索、查看详情与收藏商品。
3. **交易权限门禁**：未完成 `@njust.edu.cn` 教育邮箱验证的账号，前端引导认证且后端 API 强制拦截（返回 `403 EDU_EMAIL_REQUIRED`）：
   - 禁止发布闲置与上传图片（`POST /api/items`、`POST /api/upload`）
   - 禁止联系卖家与发送聊天消息（`POST /api/threads/inquiry`、`POST /api/threads/{id}/messages`）
   - 禁止发起面交预约与确认成交（`POST /api/orders`、`PATCH /api/orders/{id}`）
4. **真实验证码发信 + 本地开发兜底**：配置 `.env` 后通过 SMTP 向真实 `@njust.edu.cn` 发送验证码邮件；未配置 SMTP 时自动在服务端终端与界面提示开发验证码，离线/内网答辩也能完整走通全流程。

---

## 快速启动

### 方式一：Web 端启动（本地 + 局域网）
1. **确认 Python 依赖**（需 Python 3.10+）：
   ```bash
   pip install -r requirements.txt
   ```
2. **开启真实邮箱验证码**（30 秒配置，保存 `.env` 即生效、无需重启服务）：
   打开项目根目录 `.env`（或复制 `.env.example` 为 `.env`），填入你自己的 QQ / 163 邮箱和 **SMTP 授权码**（测试命令：`python server/test_smtp.py 收件人@njust.edu.cn`）。未填写时自动切换为本地演示模式，界面会直接显示 6 位验证码。
3. **启动后端服务**（绑定 `0.0.0.0:8765` 后，本机与同 Wi-Fi 手机均可访问）：
   ```bash
   python -m uvicorn server.main:app --host 0.0.0.0 --port 8765
   ```
   - 浏览器打开：`http://localhost:8765/home.html`
   - 后端接口文档（Swagger）：`http://localhost:8765/docs`

### 方式二：Android 原生 APK（`dist/litao-njust.apk`）
- 已配置完整 Android 工程（`android/`）与南理工校徽紫金桌面图标，支持真机状态栏、系统相册上传实拍、物理返回键与后端地址配置。
- 直接安装打包好的 `dist/litao-njust.apk` 到安卓手机（确保手机与电脑在同一 Wi-Fi，且电脑已按上方命令启动 `0.0.0.0:8765`；也可在 App 内「我的 → 设置 → 后端服务器地址」随时修改地址）。
- 重新编译 APK：
  ```powershell
  cd android
  .\gradlew.bat assembleDebug
  ```

> 数据库自动生成于 `server/data/litao.db`（SQLite），用户上传的实拍图保存于 `server/uploads/`，均已加入 `.gitignore`。

### 方式三：阿里云公网部署 + QQ / 163 邮箱发信（推荐手机流量随时访问）
适用于 ECS 或轻量应用服务器，系统选 Alibaba Cloud Linux 3 或 Ubuntu 22.04 / 24.04 / 26.04。

1. **放行端口**：ECS 在「安全组」入方向放行 **TCP 8080**；轻量应用服务器在「防火墙」放行 TCP 8080。后端直接监听 8080，不使用 Nginx，也不占用 80 端口。
2. **导出旧服务器数据**（有旧服务器时）：把 `deploy/backup_data.sh` 传到旧服务器执行，得到 `litao-data-*.tar.gz`，内含数据库、上传图片、会话密钥和 `.env`，请勿公开。
   ```bash
   bash backup_data.sh ~/litao
   ```
3. **打包、上传并一键安装**：
   ```powershell
   # 本机 PowerShell
   powershell -ExecutionPolicy Bypass -File deploy\pack_for_aws.ps1
   scp dist\litao-server-bundle.zip root@<阿里云公网IP>:~/
   ```
   ```bash
   # 阿里云服务器
   python3 -m zipfile -e litao-server-bundle.zip ~/litao-src
   sudo bash ~/litao-src/deploy/setup_aliyun.sh      # 安装到 /opt/litao，重复执行即升级
   ```
4. **导入旧数据**（可选）：
   ```bash
   sudo bash /opt/litao/deploy/restore_data.sh litao-data-xxxx.tar.gz
   ```
5. **配置发信邮箱**（导入的数据里已有 `.env` 时可跳过）：
   ```bash
   sudo bash /opt/litao/deploy/setup_smtp.sh
   ```
6. **开启 HTTPS**（无需域名，使用 Let's Encrypt 的 IP 证书）：安全组再放行 **TCP 80 和 443**，然后执行：
   ```bash
   sudo bash /opt/litao/deploy/setup_https.sh <阿里云公网IP>
   ```
   证书有效期约 6 天，由 `litao-cert-renew.timer` 自动续期，80 端口须一直开放。
7. **App 连接新后端**：打开 App，在服务器配置页输入 `https://<阿里云公网IP>`（未开启 HTTPS 时为 `http://<阿里云公网IP>:8080`）。

> 直接用公网 IP 访问无需域名。若把域名解析到中国内地的服务器，需要先完成 ICP 备案。

---

## 页面清单（14 屏）

| 文件 | 页面 | 说明 |
|---|---|---|
| `home.html` | 首页 | 南理工校徽头图 / 未认证提醒条 / 8 宫格双色分类 / 双列等高 Grid 流 |
| `category.html` | 分类筛选 | 分类 + 排序 + 价格筛选（支持 URL 参数直达） |
| `search.html` | 搜索结果 | SQLite 模糊检索 / 本地搜索历史 / 热搜 |
| `detail.html` | 商品详情 | 多图轮播 + 缩略图条 / 南理工认证徽标 / 收藏 / 联系卖家 / 发起交易 |
| `publish.html` | 发布闲置 | 需教育邮箱认证；支持本地实拍压缩上传落盘 + 快捷实拍图库多选 |
| `messages.html` | 消息列表 | 咨询会话 / 右侧商品缩略图 / 理淘小助手校徽头像 / 未读角标 |
| `chat.html` | 聊天对话 | 置顶商品上下文卡 / SQLite 持久化记录 / 预设卖家智能回复 |
| `profile.html` | 我的 | 南理工紫金校园卡（未登录 / 未认证 / 已认证三态）/ 交易入口 |
| `orders.html` | 我的交易 | 预约面交订单列表 / 确认成交 / 取消交易状态流转 |
| `my-posts.html` | 我的发布 | 上架 / 下架 / 删除管理 |
| `favorites.html` | 我的收藏 | 收藏列表与快捷取消收藏 |
| `settings.html` | 设置 | 登录账号与教育邮箱状态 / 南理工三校区切换 / 通知开关 / 恢复示例商品 / 退出登录 |
| `auth.html` | 登录与注册 | 账号登录 / 常用邮箱验证码注册 |
| `verify-edu.html` | 教育邮箱认证 | `@njust.edu.cn` 格式强校验 + 唯一绑定 + 验证码认证 |

---

## 目录结构

```
Litao/
├── server/
│   ├── main.py          # FastAPI 路由、接口权限门禁与静态托管
│   ├── db.py            # SQLite 表结构初始化与 13 条南理工示例数据播种
│   ├── auth.py          # scrypt 密码哈希、HMAC 会话 Cookie、验证码生成与试错限制
│   ├── mailer.py        # SMTP 邮件发送（含未配置时开发模式终端输出兜底）
│   ├── test_smtp.py     # 单命令测试真实 SMTP 发信工具
│   └── config.py        # .env 热加载与目录/密钥管理
├── deploy/
│   ├── setup_aliyun.sh  # 阿里云一键部署与 systemd 脚本
│   ├── backup_data.sh   # 从旧服务器导出数据库、图片和配置
│   ├── restore_data.sh  # 在新服务器导入上述数据
│   ├── setup_aws.sh     # AWS EC2（Ubuntu / Amazon Linux）旧版部署与 systemd 脚本
│   ├── nginx-litao.conf # 可选 Nginx 反向代理模板
│   └── pack_for_aws.ps1 # 打包服务端纯净部署包脚本
├── android/             # 原生 Android WebView 工程（edu.njust.litao）
├── design/
│   ├── home.html … verify-edu.html   # 14 屏 H5 原型页面
│   ├── assets/njust-logo.svg         # 南京理工大学官方矢量校徽
│   ├── assets/items/*.jpg            # 示例商品实拍图
│   ├── tokens.css / app.css          # 南理工紫金设计系统与桌面居中手机壳
│   ├── store.js / shell.js / app.js  # REST API 封装、5 Tab 骨架与页面交互
│   └── icons.svg / icons.js          # 线性图标与双色分类图标
├── dist/
│   ├── litao-njust.apk               # 编译好的 Android 安装包
│   └── litao-server-bundle.zip       # 用于上传云服务器的后端部署包
├── .env.example
├── requirements.txt
└── README.md
```
