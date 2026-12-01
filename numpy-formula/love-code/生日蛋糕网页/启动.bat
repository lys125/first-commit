@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 生日网页 · 启动器
set PORT=8791

echo.
echo   ============================================
echo        🎂  生日网页 · 一键启动
echo   ============================================
echo.

rem ---------- 第一步：找 Python ----------
set "PY="
where py >nul 2>nul
if %errorlevel%==0 set "PY=py"
where python >nul 2>nul
if %errorlevel%==0 set "PY=python"
where python3 >nul 2>nul
if %errorlevel%==0 set "PY=python3"

if not defined PY goto :nopython

rem ---------- 第二步：检查端口有没有被占用 ----------
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>nul
if %errorlevel%==0 set PORT=8792
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>nul
if %errorlevel%==0 set PORT=8793
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>nul
if %errorlevel%==0 set PORT=8794

echo   [1/2] 使用 %PY% 启动本地服务器（端口 %PORT%）...
echo   [2/2] 浏览器会在 2 秒后自动打开页面
echo.
echo   如果浏览器没有自动跳转，请手动复制下面这行到浏览器地址栏：
echo.
echo          http://127.0.0.1:%PORT%/
echo.
echo   --------------------------------------------
echo   看的时候请不要关掉这个黑窗口，
echo   看完了直接关掉它，网页就结束了。
echo   --------------------------------------------
echo.

start /min cmd /c "timeout /t 2 >nul & start http://127.0.0.1:%PORT%/"
%PY% -m http.server %PORT% --bind 127.0.0.1
goto :end

:nopython
echo   ✗ 没有找到 Python，网页启动不起来。
echo.
echo   办法一（推荐）：装一个 Python，只要 5 分钟
echo     1) 打开 https://www.python.org/downloads/
echo     2) 点黄色大按钮 Download Python 下载并双击安装
echo     3) 安装第一屏【务必勾选】最下面那行：
echo        [x] Add python.exe to PATH
echo     4) 装完后重新双击本文件
echo.
echo   办法二：让发给你的人直接给你一个网址，用浏览器打开就能看
echo.
pause

:end
