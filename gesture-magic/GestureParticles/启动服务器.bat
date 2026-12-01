@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

title 掌间星河 · 本地预览服务器

cd /d "%~dp0"

set PORT=8800
set URL=http://localhost:8800/index.html

echo.
echo ============================================
echo   掌间星河 · 启动本地预览服务器
echo ============================================
echo.
echo   端口: %PORT%
echo   目录: %cd%
echo.
echo   浏览器将自动打开: %URL%
echo   若未自动打开请手动复制访问。
echo.
echo   按 Ctrl+C 停止服务器
echo ============================================
echo.

REM 优先 Python 3
where py >nul 2>&1 && (
  timeout /t 1 /nobreak >nul 2>&1
  start "" "%URL%"
  py -3 -m http.server %PORT%
  goto :end
)
where python >nul 2>&1 && (
  timeout /t 1 /nobreak >nul 2>&1
  start "" "%URL%"
  python -m http.server %PORT%
  goto :end
)
where python3 >nul 2>&1 && (
  timeout /t 1 /nobreak >nul 2>&1
  start "" "%URL%"
  python3 -m http.server %PORT%
  goto :end
)

REM 没 Python 用 Node.js
where node >nul 2>&1 && (
  timeout /t 1 /nobreak >nul 2>&1
  start "" "%URL%"
  node -e "const http=require('http'),fs=require('fs'),path=require('path');const root=process.cwd();const types={'.html':'text/html','.js':'application/javascript','.css':'text/css','.tflite':'application/octet-stream','.wasm':'application/wasm','.data':'application/octet-stream','.png':'image/png','.jpg':'image/jpeg','.txt':'text/plain;charset=utf-8'};http.createServer((req,res)=>{let p=path.join(root,req.url==='/'?'index.html':decodeURIComponent(req.url.split('?')[0]));fs.readFile(p,(e,d)=>{if(e){res.writeHead(404);res.end('Not Found: '+req.url);}else{res.writeHead(200,{'Content-Type':types[path.extname(p)]||'application/octet-stream'});res.end(d);}});}).listen(%PORT%,'127.0.0.1',()=>console.log('Listening on %URL%'));"
  goto :end
)

echo.
echo ============================================
echo   错误：未找到 Python 或 Node.js
echo ============================================
echo.
echo   请安装任一环境后再试：
echo     - Python: https://www.python.org/downloads/
echo     - Node.js: https://nodejs.org/
echo.
echo   或用浏览器直接打开 index.html
echo   （鼠标模式可用，手势识别不可用）
echo.
pause

:end
endlocal