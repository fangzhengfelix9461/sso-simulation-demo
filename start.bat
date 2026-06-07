@echo off
chcp 65001 >nul
echo.
echo ============================================================
echo   SSO Demo 启动脚本
echo   将同时启动两个服务器：
echo     - 学校账号系统 IdP (端口 5001)
echo     - 学生分组系统 SP  (端口 5000)
echo ============================================================
echo.

:: 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

:: 进入脚本所在目录
cd /d "%~dp0"

:: 安装依赖
echo [步骤 1/3] 安装依赖库...
pip install -r requirements.txt -q
echo              依赖安装完成！
echo.

:: 启动 IdP（在新窗口）
echo [步骤 2/3] 启动学校账号系统（IdP，端口 5001）...
start "学校账号系统-IdP(5001)" cmd /k "python idp_server.py"
timeout /t 2 /nobreak >nul

:: 启动 SP（在新窗口）
echo [步骤 3/3] 启动学生分组系统（SP，端口 5000）...
start "学生分组系统-SP(5000)" cmd /k "python app_server.py"
timeout /t 2 /nobreak >nul

echo.
echo ============================================================
echo   两个服务器已启动！
echo.
echo   请用浏览器打开：http://localhost:5000
echo.
echo   测试账号：
echo     学生：zhangsan / 123456
echo     学生：lisi    / 123456
echo     教师：wanglaoshi / teacher123
echo ============================================================
echo.

:: 自动打开浏览器
start http://localhost:5000

echo 按任意键关闭此窗口（两个服务器窗口保持运行）...
pause >nul
