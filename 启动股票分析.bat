@echo off
chcp 65001 >nul
cd /d "C:\Users\Administrator\OneDrive\文档\daily-stock-analysis"
call .\venv\Scripts\activate.bat
set PYTHONUTF8=1
echo ========================================
echo   A股自选股智能分析系统
echo ========================================
echo.
echo   [1] 完整分析 + 飞书推送
echo   [2] 仅启动 Web 管理界面 (http://127.0.0.1:8000)
echo   [3] Web界面 + 分析 + 飞书推送
echo   [4] 定时任务模式
echo.
set /p choice="请选择 (1/2/3/4): "

if "%choice%"=="1" python main.py
if "%choice%"=="2" python main.py --webui-only
if "%choice%"=="3" python main.py --webui
if "%choice%"=="4" python main.py --schedule

pause
