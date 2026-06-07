"""
=============================================================================
程序B：服务提供商（SP）- 模拟"你的学生分组系统"
=============================================================================

现实中这就是：你开发的、部署在学校服务器上的系统

它负责：
  1. 提供学生分组功能（展示页面）
  2. 不自己管密码——把"请先登录"的用户重定向到学校账号系统（IdP）
  3. 接收IdP发来的"授权码"
  4. 用授权码换取JWT令牌
  5. 解析JWT，知道"这个人是谁、是学生还是老师"

运行端口：5000
=============================================================================
"""

import jwt           # 用来解析 JWT 令牌
import secrets       # 用来生成随机state
import requests      # 用来向IdP发起后台HTTP请求
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, redirect, render_template, session, jsonify

app = Flask(__name__)
app.secret_key = "sp-app-session-secret"   # SP自己的session密钥

# 服务器端state存储（解决跨端口session cookie问题）
# key=state值, value=过期时间
pending_states = {}

# ─────────────────────────────────────────────────────────────────────────────
# 🔧 SSO 配置（现实中这些是学校IT部门注册后给你的）
# ─────────────────────────────────────────────────────────────────────────────
SSO_CONFIG = {
    # 你的应用注册ID（在IdP那边登记过的）
    "client_id": "student-group-system",

    # 你的应用密钥（只有你的服务器知道，绝对不能给浏览器）
    "client_secret": "sp-secret-key-registered-by-school",

    # IdP的地址（现实中是学校提供的）
    "idp_base_url": "http://localhost:5001",

    # 登录完成后，IdP把用户送回来的地址（必须提前在IdP注册）
    "redirect_uri": "http://localhost:5000/callback",
}

# IdP用来签名JWT的密钥（现实中通过JWKS端点获取，这里简化）
# 注意：这是IdP的密钥，SP需要知道它才能验证JWT的真实性
IDP_SECRET_KEY = "idp-super-secret-key-only-idp-knows"


# ─────────────────────────────────────────────────────────────────────────────
# 🛡️ 登录保护装饰器（放在需要登录才能访问的页面上）
# ─────────────────────────────────────────────────────────────────────────────
def login_required(f):
    """检查用户是否已登录，没登录就发起SSO流程"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            # 用户没登录，触发SSO登录流程
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated_function


# =============================================================================
# 🏠 首页（不需要登录）
# =============================================================================
@app.route("/")
def index():
    user = session.get("user")
    return render_template("sp_index.html", user=user)


# =============================================================================
# 🚀 SSO 步骤1：发起登录，把用户重定向到IdP
# =============================================================================
@app.route("/login")
def login():
    """
    用户点击"登录"按钮后，我们把他送到学校账号系统（IdP）。
    注意：我们不显示任何密码输入框！密码只在IdP那边输入。
    """

    # 生成随机state，防止CSRF攻击（文章里提到的安全措施）
    state = secrets.token_urlsafe(16)
    session["oauth_state"] = state  # 保存在session里
    # 同时存在服务器端字典里（防止跨端口session cookie丢失）
    pending_states[state] = datetime.now() + timedelta(minutes=10)

    # 构建跳转到IdP的URL
    auth_url = (
        f"{SSO_CONFIG['idp_base_url']}/oauth2/authorize"
        f"?client_id={SSO_CONFIG['client_id']}"
        f"&redirect_uri={SSO_CONFIG['redirect_uri']}"
        f"&scope=openid email profile"
        f"&state={state}"
    )

    print(f"\n{'='*60}")
    print(f"🚀 发起SSO登录")
    print(f"   即将跳转到IdP：{auth_url}")
    print(f"   state（防伪造）：{state}")
    print(f"{'='*60}")

    # 重定向用户到IdP的登录页
    return redirect(auth_url)


# =============================================================================
# 📬 SSO 步骤2：IdP登录成功后，把用户送回这里（回调地址）
# =============================================================================
@app.route("/callback")
def callback():
    """
    这是SSO的关键！IdP把用户"弹"回来的地方。
    URL上会带着：?code=xxxxx&state=yyyyy
    """
    code = request.args.get("code")    # 一次性授权码
    state = request.args.get("state")  # 防伪造验证码
    error = request.args.get("error")  # 如果有错误

    print(f"\n{'='*60}")
    print(f"📬 收到IdP回调！")
    print(f"   授权码（code）：{code}")
    print(f"   state：{state}")

    # ── 有错误情况处理 ──
    if error:
        return render_template("sp_error.html", error=f"登录失败：{error}")

    # ── 安全验证：state必须和之前发出去的一致（防CSRF攻击）──
    # 先从session验证，再从服务器端字典验证（兼容跨端口cookie问题）
    expected_state = session.get("oauth_state")
    state_in_server = state in pending_states and datetime.now() < pending_states[state]

    if state != expected_state and not state_in_server:
        print(f"❌ state不匹配！可能是伪造的回调！")
        print(f"   期望的state：{expected_state}")
        print(f"   收到的state：{state}")
        return render_template("sp_error.html", error="安全验证失败：state不匹配")

    # 清理已使用的state
    pending_states.pop(state, None)

    if not code:
        return render_template("sp_error.html", error="没有收到授权码")

    # ── SSO 步骤3：用授权码换JWT令牌（后台请求，用户看不见）──
    print(f"\n🔄 用授权码换取JWT令牌（后台请求）...")

    try:
        token_response = requests.post(
            f"{SSO_CONFIG['idp_base_url']}/oauth2/token",
            data={
                "code": code,
                "client_id": SSO_CONFIG["client_id"],
                "client_secret": SSO_CONFIG["client_secret"],
                "redirect_uri": SSO_CONFIG["redirect_uri"],
                "grant_type": "authorization_code",
            },
            timeout=10
        )

        if token_response.status_code != 200:
            error_data = token_response.json()
            return render_template("sp_error.html",
                                   error=f"获取令牌失败：{error_data.get('message', '未知错误')}")

        token_data = token_response.json()
        id_token = token_data["id_token"]

        print(f"✅ 收到JWT令牌！")
        print(f"   令牌（前50字符）：{id_token[:50]}...")

    except requests.RequestException as e:
        return render_template("sp_error.html", error=f"无法连接到IdP：{e}")

    # ── SSO 步骤4：解析并验证JWT令牌 ──
    print(f"\n🔍 解析JWT令牌...")
    try:
        # 用IdP的公钥验证签名（确保令牌没被篡改）
        payload = jwt.decode(
            id_token,
            IDP_SECRET_KEY,
            algorithms=["HS256"],
            audience=SSO_CONFIG["client_id"]
        )

        print(f"✅ JWT验证通过！")
        print(f"   解析结果：")
        for key, value in payload.items():
            if key not in ("iat", "exp", "iss", "aud"):
                print(f"     {key}: {value}")

    except jwt.ExpiredSignatureError:
        return render_template("sp_error.html", error="令牌已过期，请重新登录")
    except jwt.InvalidTokenError as e:
        return render_template("sp_error.html", error=f"令牌无效：{e}")

    # ── SSO 步骤5：从JWT提取用户信息，建立会话 ──
    role = payload.get("custom:role", "unknown")

    # 注意：文章里强调"角色要写入数据库，从数据库读取"
    # 这里简化为直接用JWT里的角色（真实系统要写DB）
    user_info = {
        "username": payload.get("sub"),
        "name": payload.get("name"),
        "email": payload.get("email"),
        "role": role,
        "student_number": payload.get("custom:student_number"),
        "department": payload.get("custom:department"),
    }

    # 把用户信息存入session（登录完成！）
    session["user"] = user_info
    session.pop("oauth_state", None)  # 清理state

    print(f"\n🎉 SSO登录完成！")
    print(f"   用户：{user_info['name']}")
    print(f"   角色：{user_info['role']}")
    print(f"   正在跳转到仪表盘...")
    print(f"{'='*60}")

    # 根据角色跳转到不同页面
    if role == "teacher":
        return redirect("/teacher/dashboard")
    else:
        return redirect("/student/dashboard")


# =============================================================================
# 🎓 学生仪表盘（需要登录，且必须是学生）
# =============================================================================
@app.route("/student/dashboard")
@login_required
def student_dashboard():
    user = session["user"]
    if user["role"] != "student":
        return render_template("sp_error.html",
                               error="权限不足：此页面仅学生可访问")

    # 模拟分组数据
    group_data = {
        "group_name": "第3组",
        "members": ["张三", "王五", "赵六", "孙七"],
        "project": "基于机器学习的学生成绩预测系统",
        "mentor": "王老师"
    }

    return render_template("sp_student_dashboard.html",
                           user=user, group=group_data)


# =============================================================================
# 👩‍🏫 教师仪表盘（需要登录，且必须是教师）
# =============================================================================
@app.route("/teacher/dashboard")
@login_required
def teacher_dashboard():
    user = session["user"]
    if user["role"] != "teacher":
        return render_template("sp_error.html",
                               error="权限不足：此页面仅教师可访问")

    # 模拟所有分组数据
    all_groups = [
        {"id": 1, "name": "第1组", "members": ["周一", "吴二"], "project": "Web开发"},
        {"id": 2, "name": "第2组", "members": ["郑三", "冯四"], "project": "移动应用"},
        {"id": 3, "name": "第3组", "members": ["张三", "王五", "赵六"], "project": "机器学习"},
    ]

    return render_template("sp_teacher_dashboard.html",
                           user=user, groups=all_groups)


# =============================================================================
# 🚪 登出
# =============================================================================
@app.route("/logout")
def logout():
    username = session.get("user", {}).get("name", "未知用户")
    session.clear()  # 清除所有会话数据

    print(f"\n{'='*60}")
    print(f"🚪 用户登出：{username}")
    print(f"   注意：这只清除了SP的会话")
    print(f"   IdP（学校账号系统）的会话需要单独处理")
    print(f"{'='*60}")

    return redirect("/")


# =============================================================================
# 🔍 调试页面：查看当前JWT内容（仅用于学习，真实系统不应该有这个）
# =============================================================================
@app.route("/debug/session")
def debug_session():
    """让你看清楚session里存了什么"""
    user = session.get("user")
    if not user:
        return jsonify({"message": "未登录，session为空"})
    return jsonify({
        "说明": "这是你的系统session里存的用户信息",
        "数据来源": "JWT令牌（由IdP签名）",
        "存储位置": "服务器端session（用户看不到原始JWT）",
        "用户信息": user
    })


if __name__ == "__main__":
    print("="*60)
    print("📚 学生分组系统（SP）启动中...")
    print("   监听地址：http://localhost:5000")
    print("   请用浏览器访问此地址体验SSO")
    print("="*60)
    app.run(port=5000, debug=True, use_reloader=False)
