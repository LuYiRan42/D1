@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo [X] 没找到 python 命令。
  echo     先装 Python 3.11 以上，安装时勾选 Add Python to PATH，
  echo     装完重开这个窗口再试。
  echo.
  pause
  exit /b 1
)

:menu
echo.
echo ================================================
echo   文档问答  D1  -  选一个
echo ================================================
echo   1  起网页（浏览器问，默认 127.0.0.1:8000）
echo   2  重建索引（docs/ 改过才需要）
echo   3  命令行问一句（要 LLM_API_KEY）
echo   4  跑 12 条单测（不联网）
echo   5  跑 20 条评测（离线，不联网）
echo   6  老的交互向导（建索引 + 自测）
echo   0  退出
echo ================================================
set /p pick=输入序号再回车：
if "%pick%"=="1" goto web
if "%pick%"=="2" goto index
if "%pick%"=="3" goto ask
if "%pick%"=="4" goto test
if "%pick%"=="5" goto eval
if "%pick%"=="6" goto wizard
if "%pick%"=="0" exit /b 0
echo 没这个序号，重新选。
goto menu

:web
echo.
echo 起网页后浏览器打开 http://127.0.0.1:8000/   （Ctrl+C 退出）
python server.py
goto menu

:index
echo.
python minisearch.py index docs
goto menu

:ask
echo.
set /p q=问题：
python ask.py ask "%q%"
goto menu

:test
echo.
python -m unittest discover -s tests -v
goto menu

:eval
echo.
python tools\eval_run.py --no-llm
goto menu

:wizard
echo.
python tools\wizard.py
goto menu
