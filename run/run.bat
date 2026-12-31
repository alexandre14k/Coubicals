REM run/run.bat
@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYTHON_MANAGER_INCLUDE_UNMANAGED=true"

rem --- bootstrap: traditional CPython installer from python.org ---
set "PYVER=3.14.11"
set "PYEXE=%TEMP%\python-%PYVER%-bootstrap.exe"
set "PYBASE=https://www.python.org/ftp/python/%PYVER%/"

call :findpy
if defined COUBICALS_PY_LAUNCHER goto havepy

echo Python 3.14 was not found. Installing CPython %PYVER% for this user...
call :installexe
if errorlevel 1 goto fail
call :findpy
if not defined COUBICALS_PY_LAUNCHER (
    echo Installer finished but py.exe is still not on PATH.
    echo Open a new terminal and run this file again.
    goto fail
)

:havepy
"%COUBICALS_PY_LAUNCHER%" -3.14 -c "import sys; assert sys.version_info[:2] == (3,14)" >nul 2>&1
if not errorlevel 1 goto checkenv
echo Coubicals requires CPython 3.14 on Windows.
echo Step 1: Install Python 3.14 for this user with Python Install Manager.
set "answer="
set /p "answer=Press Enter to continue (Ctrl+C to cancel): "
if defined answer goto finish

:install
"%COUBICALS_PY_LAUNCHER%" install 3.14
if errorlevel 1 (
    echo Python installation failed. If using the old py launcher, install the current Python Install Manager.
    goto fail
)
echo Step 2: Verify Python 3.14 installation.
set "answer="
set /p "answer=Press Enter to continue (Ctrl+C to cancel): "
if defined answer goto finish
"%COUBICALS_PY_LAUNCHER%" -3.14 -c "import sys; assert sys.version_info[:2] == (3,14)" >nul 2>&1
if errorlevel 1 goto fail

:checkenv
if not exist "..\out\env\Scripts\python.exe" goto start
"..\out\env\Scripts\python.exe" -c "import sys; assert sys.version_info[:2] == (3,14)" >nul 2>&1
if not errorlevel 1 goto start
echo The existing Coubicals environment uses a different Python version.
echo Move out\env to out\env-before-314 and rebuild on Setup.
set "answer="
set /p "answer=Press Enter to continue (Ctrl+C to cancel): "
if defined answer goto finish
if exist "..\out\env-before-314" (
    echo Backup already exists; move it manually before continuing.
    goto fail
)
move "..\out\env" "..\out\env-before-314" >nul
if errorlevel 1 goto fail

:start
"%COUBICALS_PY_LAUNCHER%" -3.14 -B "%~dp0run.py"
exit /b %errorlevel%

:fail
echo Python 3.14 setup did not complete.
exit /b 1
:finish
exit /b 0

rem ---------------- helpers ----------------

:findpy
set "COUBICALS_PY_LAUNCHER="
if exist "%LOCALAPPDATA%\Microsoft\WindowsApps\py.exe" set "COUBICALS_PY_LAUNCHER=%LOCALAPPDATA%\Microsoft\WindowsApps\py.exe"
if defined COUBICALS_PY_LAUNCHER exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" set "COUBICALS_PY_LAUNCHER=%LOCALAPPDATA%\Programs\Python\Launcher\py.exe"
if defined COUBICALS_PY_LAUNCHER exit /b 0
for /f "delims=" %%P in ('where py.exe 2^>nul') do if not defined COUBICALS_PY_LAUNCHER set "COUBICALS_PY_LAUNCHER=%%P"
exit /b 0

:installexe
set "ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "ARCH=%PROCESSOR_ARCHITEW6432%"
if /i "%ARCH%"=="AMD64" (
    set "PYFILE=python-%PYVER%-amd64.exe"
) else if /i "%ARCH%"=="ARM64" (
    set "PYFILE=python-%PYVER%-arm64.exe"
) else if /i "%ARCH%"=="x86" (
    set "PYFILE=python-%PYVER%.exe"
) else (
    echo Unsupported architecture "%ARCH%".
    exit /b 1
)
set "PYURL=%PYBASE%%PYFILE%"
echo Downloading %PYURL%
if exist "%PYEXE%" del /q "%PYEXE%" >nul 2>&1
curl.exe -fL --retry 3 --retry-delay 2 -o "%PYEXE%" "%PYURL%"
if errorlevel 1 (
    echo Download failed. You can also install Python %PYVER% manually from
    echo the release page: https://www.python.org/downloads/release/python-31411/
    exit /b 1
)
echo Running %PYFILE% /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0
"%PYEXE%" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" exit /b 0
if "%RC%"=="3010" exit /b 0
echo Installer failed with exit code %RC%.
exit /b %RC%
