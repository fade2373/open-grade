@echo off
chcp 65001 >nul
rem Windows 双击启动。第一次会自动安装依赖，需要联网几分钟。
cd /d "%~dp0"
where uv >nul 2>nul && (uv run --no-dev open-grade %* & goto end)
if exist .venv\Scripts\python.exe goto run
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>nul || (echo 需要 Python 3.10 以上，请到 https://www.python.org/downloads/ 安装，并勾选 Add to PATH。& goto end)
echo 第一次启动，正在安装依赖…
py -3 -m venv .venv && .venv\Scripts\python -m pip install -q . || (rmdir /s /q .venv & echo 安装失败，请检查网络后重试。& goto end)
:run
.venv\Scripts\python -m opengrade %*
:end
pause
