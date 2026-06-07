# 模拟流程实验 —— 从零理解单点登录（SSO）

> 这是一个完全在你本地电脑上运行的 SSO 教学 demo，模拟真实的学校 SSO 场景。  
> 通过两台本地服务器模拟"学校账号系统"和"你自己的系统"之间的 OAuth2/OIDC 认证流程。

---

## 📁 文件结构说明（先搞清楚每个文件是干什么的）

```
sso-demo/
│
├── idp_server.py          ← 程序A：模拟"学校账号系统"（IdP·身份提供商）
│                             运行在 localhost:5001
│                             对应现实中的 Microsoft 365 / Azure AD
│                             ⚠️ 现实中你不需要写这个，学校IT部门已经有了
│
├── app_server.py          ← 程序B：模拟"你的学生分组系统"（SP·服务提供商）
│                             运行在 localhost:5000
│                             ✅ 这才是你以后真正要开发的系统
│
├── templates/
│   ├── idp_login.html     ← 学校的登录页（用户在这里输密码）
│   │                         对应现实中微软的登录页，你的系统永远看不到密码
│   ├── sp_index.html      ← 你的系统首页（含SSO流程图解说明）
│   ├── sp_student_dashboard.html  ← 学生登录成功后看到的仪表盘
│   ├── sp_teacher_dashboard.html  ← 教师登录成功后看到的仪表盘
│   └── sp_error.html      ← 出错时显示的错误页面
│
├── requirements.txt       ← 需要安装的Python库（Flask、JWT等）
├── start.bat              ← Windows一键启动脚本（双击即可）
└── README.md              ← 本文件（你正在读的这个）
```

**核心理解：**
- `idp_server.py` = **你不需要写的部分**（现实中是微软的云服务）
- `app_server.py` = **你需要写的部分**（你开发的应用）

---

## 🚀 第一轮：快速跑起来（3步）

### 第1步：安装依赖
打开命令提示符（CMD），运行：
```
pip install -r C:\Users\Lenovo\Desktop\sso-demo\requirements.txt
```

### 第2步：启动两个服务器

**方式一：双击 `start.bat`**（推荐，自动打开两个黑窗口）

**方式二：手动开两个CMD窗口**
```
# CMD窗口1：启动学校账号系统（IdP）
cd /d C:\Users\Lenovo\Desktop\sso-demo
python idp_server.py

# CMD窗口2：启动学生分组系统（SP）
cd /d C:\Users\Lenovo\Desktop\sso-demo
python app_server.py
```

启动成功后你会看到两个黑色CMD窗口一直开着，这是正常的。

### 第3步：打开浏览器

打开 Chrome 或 Edge，访问：
```
http://localhost:5000
```

---

## 🎯 第二轮：手把手完整体验 SSO 登录流程

> 按照下面的步骤一步一步操作，每一步都有解释发生了什么

### ▶ Step 1：访问你的系统首页

打开浏览器，输入：
```
http://localhost:5000
```

**你会看到：** 学生分组系统首页，有一张 SSO 流程图（用户→学生分组系统→学校账号中心→登录成功）。

**这个页面是哪个文件渲染的：** `app_server.py` 里的 `index()` 函数 + `templates/sp_index.html`

---

### ▶ Step 2：找到登录按钮并点击

向下滚动页面，找到绿色大按钮：**「🏠 使用学校账号登录（SSO）」**

**点击它之前先记住：** 地址栏现在是 `localhost:5000`

**点击后立刻看地址栏：** 地址栏会变成 `localhost:5001/oauth2/authorize?client_id=...`

这就是"重定向"！你的系统把你送到了学校那边。

**背后发生了什么（`app_server.py` 里的 `/login` 函数）：**
```python
# 生成随机state防止伪造
state = secrets.token_urlsafe(16)

# 构建跳转URL
auth_url = "http://localhost:5001/oauth2/authorize?client_id=student-group-system&..."

# 把浏览器重定向过去
return redirect(auth_url)
```

---

### ▶ Step 3：在学校那边输密码

你现在看到的是**学校账号系统的登录页**（蓝色背景，`localhost:5001`）。

页面上黄色框写着：**「你的密码只在这里输入，该应用看不到你的密码」**——这就是 SSO 的安全核心。

输入以下任一测试账号：

| 学号/工号 | 密码 | 角色 |
|-----------|------|------|
| zhangsan | 123456 | 学生 |
| lisi | 123456 | 学生 |
| wanglaoshi | teacher123 | 教师 |

输完后点击「🔑 登录到学校账号」。

**这个页面是哪个文件渲染的：** `idp_server.py` + `templates/idp_login.html`

---

### ▶ Step 4：观察地址栏快速跳回

点击登录后，你会看到地址栏**快速经历**：
```
localhost:5001/oauth2/authorize?...    ← 学校登录页
    ↓（验证密码成功）
localhost:5000/callback?code=xxxxx&state=yyyyy   ← 带授权码回来（一闪而过）
    ↓（后台用授权码换JWT）
localhost:5000/student/dashboard       ← 最终落地页
```

中间那步"一闪而过"的 `?code=xxxxx` 就是"授权码"——一次性的，5分钟内有效。

---

### ▶ Step 5：看到登录成功页面

你现在应该看到学生仪表盘，显示：
- 你的姓名：张三
- 你的邮箱：zhangsan@school.edu
- 你的分组信息

**这个页面是哪个文件渲染的：** `app_server.py` 里的 `/student/dashboard` + `templates/sp_student_dashboard.html`

---

### ▶ Step 6（进阶）：查看你的系统存了什么

登录成功后，访问：
```
http://localhost:5000/debug/session
```

你会看到类似这样的 JSON：
```json
{
  "用户信息": {
    "username": "zhangsan",
    "name": "张三",
    "email": "zhangsan@school.edu",
    "role": "student",
    "department": "计算机学院"
  },
  "数据来源": "JWT令牌（由IdP签名）"
}
```

这些信息来自 IdP 颁发的 JWT 令牌，你的系统解析后存在了 session 里。

---

### ▶ Step 7（进阶）：用教师账号登录

先登出（访问 `http://localhost:5000/logout`），然后重新用 `wanglaoshi` / `teacher123` 登录，看看教师看到的页面和学生有什么不同。

---

## 🔍 边跑边观察的技巧

### 看 CMD 黑窗口的实时日志

**IdP 那个黑窗口会显示：**
```
====================================================
📨 IdP收到登录请求
   来自应用：学生分组系统 (student-group-system)
   登录成功后跳回：http://localhost:5000/callback
====================================================
✅ 密码验证成功！
   用户：张三（zhangsan）
🎫 生成授权码：Wt3Kj8mNpQ2rS5vX
🚀 重定向回SP：http://localhost:5000/callback?code=...
```

**SP 那个黑窗口会显示：**
```
🚀 发起SSO登录
📬 收到IdP回调！
🔄 用授权码换取JWT令牌（后台请求）...
✅ 收到JWT令牌！
🔍 解析JWT令牌...
✅ JWT验证通过！
🎉 SSO登录完成！
```

两个窗口的日志合起来，就是一次完整 SSO 的全部数据流。

---

## 🔐 SSO 是什么（最简单的解释）

### 没有 SSO 的世界

你开发了学生分组系统，需要：
- ❌ 做注册页面
- ❌ 做登录页面
- ❌ 存储密码（还要加密！）
- ❌ 处理"忘记密码"
- ❌ 管理全校几万人的账号

每个新系统都要重复，每个学生要记好几个不同密码。

### 有了 SSO

- ✅ 学校已经有了账号系统（Microsoft 365）
- ✅ 你的系统说："我信任学校，学校说谁来了就是谁"
- ✅ 学生用一个账号密码登录所有系统
- ✅ 你完全不需要管密码！

---

## 👥 SSO 的三个角色

| 角色 | 英文名 | 通俗理解 | Demo中 | 真实场景 |
|------|--------|---------|--------|---------|
| 用户 | User | 要登录的人 | 你 | 学生/老师 |
| 身份提供商 | IdP | 管账号的，确认你是谁 | localhost:5001 | 学校Microsoft 365 |
| 服务提供商 | SP | 提供实际功能的系统 | localhost:5000 | 你的学生分组系统 |

---

## 📋 SSO 完整技术流程（逐步拆解）

```
用户浏览器                你的系统(SP:5000)           学校系统(IdP:5001)
    │                          │                           │
    │── 访问 localhost:5000 ──>│                           │
    │                          │                           │
    │<── 重定向到IdP ──────────│ 生成state，构建授权URL    │
    │                          │                           │
    │── 到达IdP登录页 ─────────────────────────────────>  │
    │                          │                           │
    │── 输入学号密码 ──────────────────────────────────>  │
    │                          │                    验证密码│
    │<── 重定向回SP+授权码 ────────────────────────────── │
    │                          │                           │
    │── 到达SP的/callback ────>│                           │
    │                     验证state                        │
    │                    后台请求换JWT ──────────────────> │
    │                          │                    颁发JWT │
    │                          │<────────────────────────── │
    │                    解析JWT，建立session               │
    │<── 显示仪表盘 ───────────│                           │
```

---

## 🌍 从 Demo 到真实学校系统的对照

| Demo 中的 | 真实场景中对应的 |
|-----------|----------------|
| `localhost:5001` | 学校的 Microsoft 365 / Azure AD |
| `idp_server.py` | 微软的云服务（你不需要自己写）|
| `client_id: "student-group-system"` | 向学校IT部门申请的应用ID |
| `client_secret: "sp-secret-key"` | 学校IT部门给你的密钥 |
| `USERS_DATABASE` | 学校的 Active Directory 用户目录 |
| JWT 里的 `custom:role` | 学校 AD 里的 extensionattribute10 |
| `redirect_uri: localhost:5000/callback` | 你部署到服务器上的真实域名 |
| 两个程序在同一台电脑 | IdP 在学校云，SP 在你的服务器 |

---

## ❓ 常见问题

**Q：启动时报错 "Port already in use"？**
A：端口被占用了。打开任务管理器，结束所有 `python.exe` 进程，重新启动。

**Q：点击登录后显示"state不匹配"？**
A：这是安全机制正常工作。重新从首页点登录即可，不要在已跳转到IdP的页面上直接刷新。

**Q：为什么要用两个端口？**
A：模拟两个不同的服务器。IdP（5001）是学校的服务器，SP（5000）是你的服务器，它们通过网络通信。

**Q：JWT 为什么不会被篡改？**
A：JWT 最后一部分是"签名"，用 IdP 的私钥生成。SP 用 IdP 的公钥验证签名，如果内容被改了签名就对不上，立即拒绝。

**Q：真实情况下我需要自己写 IdP 吗？**
A：完全不需要！IdP 是学校的 Microsoft 365，已经存在了。你只需要写 SP，然后去学校 IT 部门登记注册。

---

## 📚 下一步学习路径

1. **能跑通 Demo** → 你已经理解了 SSO 基本原理 ✅
2. **联系学校 IT 部门** → 申请注册你的应用，获取真实的 `client_id` 和 OIDC 配置
3. **改造你的系统** → 把 `SSO_CONFIG` 里的地址换成学校真实地址
4. **部署到服务器** → 把代码放到学校给你的服务器上，把 `localhost:5000` 换成真实域名
