"""
=============================================================================
程序A：身份提供商（IdP）- 模拟"学校账号系统"
=============================================================================

现实中这就是：学校的 Microsoft 365 / Azure AD

它负责：
  1. 管理所有用户账号（用户名、密码、角色）
  2. 提供登录页面
  3. 验证密码后，发放"授权码"
  4. 用"授权码"换取"JWT令牌"（包含用户信息）

运行端口：5001
=============================================================================
"""

import jwt           # 用来生成 JWT 令牌
import json
import secrets       # 用来生成随机授权码
from datetime import datetime, timedelta
from flask import Flask, request, redirect, render_template, jsonify, session

app = Flask(__name__)
app.secret_key = "idp-super-secret-key-only-idp-knows"  # IdP自己的密钥，SP不知道

# ─────────────────────────────────────────────────────────────────────────────
# 📚 学校的用户数据库（现实中这是 Microsoft 365 里的账号）
# ─────────────────────────────────────────────────────────────────────────────
USERS_DATABASE = {
    "zhangsan": {
        "password": "123456",
        "name": "张三",
        "email": "zhangsan@school.edu",
        "role": "student",        # 学生
        "student_id": "2024001",
        "department": "计算机学院"
    },
    "lisi": {
        "password": "123456",
        "name": "李四",
        "email": "lisi@school.edu",
        "role": "student",        # 学生
        "student_id": "2024002",
        "department": "数学学院"
    },
    "wanglaoshi": {
        "password": "teacher123",
        "name": "王老师",
        "email": "wang@school.edu",
        "role": "teacher",        # 教师
        "student_id": None,
        "department": "计算机学院"
    },
}

# ─────────────────────────────────────────────────────────────────────────────
# 📋 已注册的"服务提供商"（SP）列表
# 现实中：你需要先去学校IT部门登记你的系统，拿到 client_id 和 client_secret
# ─────────────────────────────────────────────────────────────────────────────
REGISTERED_APPS = {
    "student-group-system": {
        "client_secret": "sp-secret-key-registered-by-school",
        "app_name": "学生分组系统",
        "redirect_uris": ["http://localhost:5000/callback"],  # 允许跳回的地址
    }
}

# 临时存放"授权码"（一次性使用，换完就删）
authorization_codes = {}


# =============================================================================
# 🔍 SSO 步骤1：SP把用户重定向到这里（IdP的授权端点）
# =============================================================================
@app.route("/oauth2/authorize")
def authorize():
    """
    这是IdP的"大门"——SP会把用户送到这里来。
    
    URL参数说明（这是OAuth 2.0的标准格式）：
    - client_id:      是哪个APP在请求？（学生分组系统）
    - redirect_uri:   登录完成后，跳回哪里？
    - scope:          请求哪些信息？（openid = 要求基本身份信息）
    - state:          防止伪造攻击用的随机数
    """
    client_id = request.args.get("client_id")
    redirect_uri = request.args.get("redirect_uri")
    scope = request.args.get("scope", "openid")
    state = request.args.get("state", "")

    # ── 安全检查：这个APP有没有注册过？ ──
    if client_id not in REGISTERED_APPS:
        return f"❌ 错误：未知的应用 '{client_id}'，请先联系学校IT部门注册。", 400

    app_info = REGISTERED_APPS[client_id]

    # ── 安全检查：回调地址是否在白名单里？ ──
    if redirect_uri not in app_info["redirect_uris"]:
        return f"❌ 错误：非法的回调地址，防止钓鱼攻击。", 400

    print(f"\n{'='*60}")
    print(f"📨 IdP收到登录请求")
    print(f"   来自应用：{app_info['app_name']} ({client_id})")
    print(f"   登录成功后跳回：{redirect_uri}")
    print(f"{'='*60}")

    # 把这些参数保存在session里，登录成功后要用
    session["oauth_params"] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "app_name": app_info["app_name"]
    }

    # 显示登录页面（就是你平时看到的"请输入学校账号密码"那个页面）
    return render_template("idp_login.html", app_name=app_info["app_name"])


# =============================================================================
# 🔑 SSO 步骤2：用户提交密码，IdP验证并发放"授权码"
# =============================================================================
@app.route("/oauth2/login", methods=["POST"])
def login():
    """用户点击"登录"按钮后，这里处理验证"""
    username = request.form.get("username")
    password = request.form.get("password")
    oauth_params = session.get("oauth_params")

    if not oauth_params:
        return "❌ 会话已过期，请重新开始。", 400

    # ── 验证密码 ──
    user = USERS_DATABASE.get(username)
    if not user or user["password"] != password:
        print(f"❌ 登录失败：用户名或密码错误（{username}）")
        return render_template(
            "idp_login.html",
            app_name=oauth_params["app_name"],
            error="用户名或密码错误！"
        )

    print(f"\n{'='*60}")
    print(f"✅ 密码验证成功！")
    print(f"   用户：{user['name']}（{username}）")
    print(f"   角色：{user['role']}")
    print(f"{'='*60}")

    # ── 生成一次性"授权码"（短暂有效，只能用一次）──
    auth_code = secrets.token_urlsafe(16)

    # 把用户信息和这个授权码绑定，等SP来兑换
    authorization_codes[auth_code] = {
        "username": username,
        "user_info": user,
        "client_id": oauth_params["client_id"],
        "expires_at": datetime.now() + timedelta(minutes=5)  # 5分钟有效期
    }

    print(f"\n🎫 生成授权码：{auth_code}")
    print(f"   ⚠️  这个码只能用一次，5分钟内有效")

    # ── 带着授权码和state，跳回SP的回调地址 ──
    redirect_url = (
        f"{oauth_params['redirect_uri']}"
        f"?code={auth_code}"
        f"&state={oauth_params['state']}"
    )

    print(f"\n🚀 重定向回SP：{redirect_url}")
    print(f"{'='*60}")

    return redirect(redirect_url)


# =============================================================================
# 🪙 SSO 步骤3：SP拿授权码来换JWT令牌（后台请求，用户看不见）
# =============================================================================
@app.route("/oauth2/token", methods=["POST"])
def token():
    """
    这是服务器对服务器的通信，浏览器看不见。
    SP用授权码+自己的secret来换取JWT令牌。
    """
    code = request.form.get("code")
    client_id = request.form.get("client_id")
    client_secret = request.form.get("client_secret")

    print(f"\n{'='*60}")
    print(f"🔄 SP来换取JWT令牌")
    print(f"   授权码：{code}")
    print(f"   client_id：{client_id}")

    # ── 验证授权码 ──
    code_data = authorization_codes.get(code)
    if not code_data:
        print(f"❌ 授权码无效或已使用")
        return jsonify({"error": "invalid_grant", "message": "授权码无效或已使用"}), 400

    # ── 验证授权码是否过期 ──
    if datetime.now() > code_data["expires_at"]:
        del authorization_codes[code]
        print(f"❌ 授权码已过期")
        return jsonify({"error": "invalid_grant", "message": "授权码已过期"}), 400

    # ── 验证client_id和secret ──
    app_info = REGISTERED_APPS.get(client_id)
    if not app_info or app_info["client_secret"] != client_secret:
        print(f"❌ client_secret验证失败")
        return jsonify({"error": "invalid_client", "message": "应用验证失败"}), 401

    # ── 授权码只能用一次，立即删除 ──
    del authorization_codes[code]

    user_info = code_data["user_info"]

    # ── 生成 JWT ID Token（这就是文章里讲的"令牌"）──
    now = datetime.now()
    payload = {
        # ── 标准JWT字段 ──
        "iss": "http://localhost:5001",        # 谁发的（IdP地址）
        "sub": code_data["username"],          # 用户唯一标识
        "aud": client_id,                      # 给谁用的（SP的client_id）
        "iat": now,                            # 发放时间
        "exp": now + timedelta(hours=1),       # 过期时间（1小时后）

        # ── 用户信息字段（这就是文章里的"属性"）──
        "email": user_info["email"],
        "name": user_info["name"],
        "custom:role": user_info["role"],      # 角色（student/teacher）
        "custom:student_number": user_info["student_id"],
        "custom:department": user_info["department"],
    }

    # 用IdP的私钥签名（防止篡改）
    # HS256 = HMAC-SHA256，这里用对称密钥简化，真实场景用RSA非对称密钥
    id_token = jwt.encode(payload, app.secret_key, algorithm="HS256")

    print(f"\n✅ JWT ID Token 生成成功！")
    print(f"   用户：{user_info['name']}")
    print(f"   角色：{user_info['role']}")
    print(f"   令牌有效期：1小时")
    print(f"\n📦 JWT令牌内容（已解码，方便你看）：")
    for key, value in payload.items():
        if key not in ("iat", "exp"):
            print(f"   {key}: {value}")
    print(f"{'='*60}")

    return jsonify({
        "access_token": id_token,
        "id_token": id_token,
        "token_type": "Bearer",
        "expires_in": 3600
    })


# =============================================================================
# 📖 IdP的公共信息端点（SP可以来查询IdP的配置）
# =============================================================================
@app.route("/.well-known/openid-configuration")
def openid_configuration():
    """OIDC标准：SP可以通过这个地址自动获取IdP的配置"""
    return jsonify({
        "issuer": "http://localhost:5001",
        "authorization_endpoint": "http://localhost:5001/oauth2/authorize",
        "token_endpoint": "http://localhost:5001/oauth2/token",
        "scopes_supported": ["openid", "email", "profile"],
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
    })


@app.route("/")
def index():
    return """
    <h2>🏫 学校账号系统（IdP - 身份提供商）</h2>
    <p>这是模拟学校的账号中心，运行在端口 5001。</p>
    <p>正常情况下用户不直接访问这里，而是由"学生分组系统"把用户<strong>重定向</strong>到这里。</p>
    <hr>
    <h3>预置的测试账号：</h3>
    <ul>
        <li>学生：zhangsan / 123456</li>
        <li>学生：lisi / 123456</li>
        <li>教师：wanglaoshi / teacher123</li>
    </ul>
    <p>👉 请访问 <a href="http://localhost:5000">http://localhost:5000</a>（学生分组系统）来体验SSO</p>
    """


if __name__ == "__main__":
    print("="*60)
    print("🏫 学校账号系统（IdP）启动中...")
    print("   监听地址：http://localhost:5001")
    print("="*60)
    app.run(port=5001, debug=True, use_reloader=False)
