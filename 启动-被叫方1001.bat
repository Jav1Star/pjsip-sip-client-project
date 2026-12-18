@echo off
chcp 65001 >nul
title 被叫方 - 1001
cd /d "%~dp0bin"
echo ================================================
echo   被叫方 (账号 1001) 已启动
echo   当看到 Incoming call 提示时, 按 a 接听, 按 h 拒绝
echo ================================================
pjsua.exe --null-audio --no-tcp --local-port 5062 --id sip:1001@127.0.0.1
