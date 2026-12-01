@echo off
chcp 65001 >nul
title Love Yourself.py

del /q "%TEMP%\loveyou_err.txt" 2>nul

set "PYSRC=%~dp0heart_popups.py"
if not exist "%PYSRC%" set "PYSRC=C:\Users\HUAWEI\Documents\Codex\2026-10-14\ni\outputs\heart_popups.py"

powershell -NoProfile -Command "& {[Console]::CursorVisible=$false;try{$src=@(Get-Content -LiteralPath $env:PYSRC -Encoding UTF8);if($src.Count -eq 0){exit};$w={param($j)$l=$src[$j];$c='DarkGreen';if($l -match '^\s*#'){$c='DarkGray'}elseif($l -match '^\s*(import|from|def|for|while|return|if|else|elif)'){$c='Magenta'};Write-Host ('{0,4} ' -f $j) -NoNewline -ForegroundColor DarkGray;Write-Host $l -ForegroundColor $c};$h=$Host.UI.RawUI.WindowSize.Height;$n=[Math]::Min($src.Count,($h-2));for($j=0;$j -lt $n;$j++){& $w $j};Write-Host '按空格继续' -ForegroundColor Cyan;while($true){$k=$Host.UI.RawUI.ReadKey('NoEcho,IncludeKeyDown');if($k.VirtualKeyCode -eq 32){break}};cls;$proc=Start-Process -FilePath 'python' -ArgumentList $env:PYSRC -NoNewWindow -PassThru;$i=$n;while($true){& $w $i;$i++;if($i -ge $src.Count){$i=0};if($proc.HasExited){break};Start-Sleep -Milliseconds 70}}catch{($_ | Out-String) | Out-File -LiteralPath ($env:TEMP+'\loveyou_err.txt') -Encoding UTF8}finally{[Console]::ResetColor();[Console]::CursorVisible=$true;cls}}"

if exist "%TEMP%\loveyou_err.txt" (
    echo.
    echo ====== 错误详情 ======
    type "%TEMP%\loveyou_err.txt"
    echo.
    pause
)
exit
