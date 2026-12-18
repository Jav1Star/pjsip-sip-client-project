@echo off
rem Caller 1000: local port 5060, dial target 1001@127.0.0.1:5062
rem Opens the GUI and starts the client automatically.
call "%~dp0sip-gui.bat" --preset caller --autostart
