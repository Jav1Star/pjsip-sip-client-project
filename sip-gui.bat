@echo off
setlocal
rem ==========================================================================
rem  SIP Softphone - GUI launcher (Python Tkinter + PJSIP pjsua.exe)
rem  Double-click to open the GUI, or pass options through to gui\sip_gui.py
rem  (for example:  sip-gui.bat --preset callee --autostart ).
rem ==========================================================================
cd /d "%~dp0"

rem ---- 1. Find a Python 3 with tkinter: py launcher, python on PATH, then
rem         the usual per-user install folders ------------------------------
set "PYCMD="
py -3 -c "import tkinter" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD (
    python -c "import tkinter" >nul 2>nul
    if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
    for %%V in (313 312 311 310) do (
        if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
            "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" -c "import tkinter" >nul 2>nul
            if not errorlevel 1 set "PYCMD=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
        )
    )
)
if not defined PYCMD (
    echo [ERROR] Python 3 with tkinter was not found.
    echo         Please install Python 3 and enable the "tcl/tk and IDLE" option.
    pause
    exit /b 1
)

rem ---- 2. Prefer pythonw so no console window is left behind the GUI -------
set "RUNCMD="
if /i "%PYCMD%"=="py -3" set "RUNCMD=pyw -3"
if not defined RUNCMD (
    for %%I in ("%PYCMD%") do if exist "%%~dpIpythonw.exe" set "RUNCMD=%%~dpIpythonw.exe"
)
if not defined RUNCMD if /i "%PYCMD%"=="python" (
    for /f "delims=" %%I in ('where pythonw 2^>nul') do if not defined RUNCMD set "RUNCMD=%%I"
)
if not defined RUNCMD set "RUNCMD=%PYCMD%"

rem ---- 3. Start the GUI and forward all arguments --------------------------
start "" %RUNCMD% "%~dp0gui\sip_gui.py" %*
exit /b 0
