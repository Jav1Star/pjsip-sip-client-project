@echo off
rem Callee 1001: local port 5062
rem Opens the GUI and starts the client automatically.
call "%~dp0sip-gui.bat" --preset callee --autostart
