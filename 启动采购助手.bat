@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title 设备采购助手 - 本地服务

where py >nul 2>nul
if not errorlevel 1 goto use_py
where python >nul 2>nul
if errorlevel 1 goto no_python
goto use_python

:use_py
echo 正在启动设备采购助手…
echo 浏览器地址：http://localhost:8765
echo 请保持此窗口打开。服务意外退出时会在 10 秒后尝试重启。
echo 按 Ctrl+C 可停止服务。
echo.
:restart_py
py -3 server.py
echo.
echo 服务已退出。若是端口被占用，请关闭旧的服务窗口后再启动。
echo 10 秒后重试；按 Ctrl+C 取消。
timeout /t 10 /nobreak >nul
goto restart_py

:use_python
echo 正在启动设备采购助手…
echo 浏览器地址：http://localhost:8765
echo 请保持此窗口打开。服务意外退出时会在 10 秒后尝试重启。
echo 按 Ctrl+C 可停止服务。
echo.
:restart_python
python server.py
echo.
echo 服务已退出。若是端口被占用，请关闭旧的服务窗口后再启动。
echo 10 秒后重试；按 Ctrl+C 取消。
timeout /t 10 /nobreak >nul
goto restart_python

:no_python
echo 未找到 Python。请先安装 Python 3，并勾选 Add Python to PATH。
pause
exit /b 1
