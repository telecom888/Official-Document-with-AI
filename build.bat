@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo   党政机关公文智能处理系统 打包脚本
echo ========================================
echo.

cd /d "%~dp0"

echo 当前目录: %CD%
echo.

echo [1/5] 检查前端构建...
if not exist "frontend\dist\index.html" (
    echo 前端未构建，正在构建...
    cd frontend
    call npm install
    call npm run build
    cd ..
) else (
    echo 前端已构建
)

echo.
echo [2/5] 检查 Python 环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

echo.
echo [3/5] 安装依赖...
pip install -r backend\requirements.txt -q

echo.
echo [4/5] 生成图标...
python backend\create_icon.py

echo.
echo [5/5] 开始打包...
python -m PyInstaller govpage.spec --clean --noconfirm --distpath dist --workpath build

if errorlevel 1 (
    echo.
    echo 打包失败！
    pause
    exit /b 1
)

echo.
echo ========================================
echo   打包完成！
echo   输出文件: dist\党政机关公文智能处理系统.exe
echo ========================================
pause
