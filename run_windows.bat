@echo off
REM Stoxxo Trading Application - Windows Launcher
REM This script automatically sets up and launches the trading application
REM Features: Auto-recovery, stale PID cleanup, exponential backoff for transient errors

setlocal enabledelayedexpansion

REM Initialize retry counter for transient errors
set RETRY_COUNT=0
set MAX_RETRIES=3
set RETRY_DELAY=2

echo ========================================
echo Stoxxo Trading Application Launcher
echo ========================================
echo.

REM ============================================
REM 0. Cleanup Stale PID Files
REM ============================================
echo [0/7] Checking for stale PID files...

if exist "app.pid" (
    echo Found PID file. Checking if any processes are still running...
    
    REM Read all PIDs from file and check each one
    set FOUND_RUNNING=0
    for /f "tokens=*" %%p in (app.pid) do (
        REM Check if process exists
        tasklist /FI "PID eq %%p" 2>nul | find /I /N "python" >nul
        if !ERRORLEVEL! equ 0 (
            echo WARNING: Application appears to be already running (PID: %%p^)
            echo If this is incorrect, manually delete app.pid and try again.
            set FOUND_RUNNING=1
        )
    )
    
    if !FOUND_RUNNING! equ 1 (
        echo.
        pause
        exit /b 1
    ) else (
        echo ✓ No running processes found in PID file.
    )
) else (
    echo ✓ No PID file found.
)
echo.

REM ============================================
REM 1. Check Python Installation
REM ============================================
echo [1/7] Checking Python installation...

where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ❌ ERROR: Python is not installed or not in PATH.
    echo.
    echo Please install Python 3.11 or higher from:
    echo https://www.python.org/downloads/
    echo.
    echo Make sure to check "Add Python to PATH" during installation.
    echo.
    echo Troubleshooting:
    echo - Restart your terminal after installing Python
    echo - Verify installation: Open Command Prompt and type "python --version"
    echo - Check PATH environment variable includes Python directory
    pause
    exit /b 1
)

echo ✓ Python found: 
python --version
echo.

REM ============================================
REM 2. Validate Python Version
REM ============================================
echo [2/7] Validating Python version...

REM Get Python version and extract major.minor
for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i

REM Extract major and minor version numbers
for /f "tokens=1,2 delims=." %%a in ("%PYTHON_VERSION%") do (
    set PYTHON_MAJOR=%%a
    set PYTHON_MINOR=%%b
)

REM Check if version is 3.11 or higher
if %PYTHON_MAJOR% lss 3 (
    echo ❌ ERROR: Python 3.11+ required. Found: %PYTHON_VERSION%
    echo.
    echo Please upgrade Python from https://www.python.org/downloads/
    echo.
    echo Current version: %PYTHON_VERSION%
    echo Required version: 3.11 or higher
    echo.
    echo After upgrading:
    echo 1. Uninstall old Python version
    echo 2. Install Python 3.11+
    echo 3. Restart your terminal
    echo 4. Run this script again
    pause
    exit /b 1
)

if %PYTHON_MAJOR% equ 3 (
    if %PYTHON_MINOR% lss 11 (
        echo ⚠ WARNING: Python 3.11+ recommended. Found: %PYTHON_VERSION%
        echo The application may not work correctly with older versions.
        echo Please consider upgrading to Python 3.11 or higher.
        echo.
    )
)

echo ✓ Python version OK: %PYTHON_VERSION%
echo.

REM ============================================
REM 3. Virtual Environment Setup with Auto-Recovery
REM ============================================
echo [3/7] Setting up virtual environment...

:VENV_SETUP
REM Check if virtual environment exists and is valid
set VENV_VALID=0
if exist ".venv\Scripts\python.exe" (
    if exist ".venv\Scripts\pip.exe" (
        if exist ".venv\Scripts\activate.bat" (
            REM Test if Python executable is functional
            .venv\Scripts\python.exe --version >nul 2>&1
            if !ERRORLEVEL! equ 0 (
                set VENV_VALID=1
            )
        )
    )
)

REM If venv is corrupted or missing, recreate it
if %VENV_VALID% equ 0 (
    if exist ".venv" (
        echo ⚠ Detected corrupted virtual environment. Recreating...
        echo Removing corrupted venv...
        rmdir /s /q .venv 2>nul
        
        REM Wait a moment for filesystem to catch up
        timeout /t 1 /nobreak >nul
    ) else (
        echo Creating new virtual environment...
    )
    
    REM Create virtual environment with retry logic
    set VENV_CREATE_RETRY=0
    :VENV_CREATE_RETRY_LOOP
    python -m venv .venv
    if %ERRORLEVEL% neq 0 (
        set /a VENV_CREATE_RETRY+=1
        if !VENV_CREATE_RETRY! lss 3 (
            echo ⚠ Virtual environment creation failed. Retrying in 2 seconds... (Attempt !VENV_CREATE_RETRY!/3^)
            timeout /t 2 /nobreak >nul
            goto VENV_CREATE_RETRY_LOOP
        ) else (
            echo ❌ ERROR: Failed to create virtual environment after 3 attempts.
            echo.
            echo Possible causes:
            echo - Insufficient disk space (check available space^)
            echo - Permission issues (try running as Administrator^)
            echo - Python installation is incomplete (reinstall Python^)
            echo - Antivirus blocking file creation (add exception^)
            echo - Disk write errors (check disk health^)
            echo.
            echo Troubleshooting steps:
            echo 1. Check disk space: dir
            echo 2. Try running as Administrator
            echo 3. Temporarily disable antivirus
            echo 4. Check Python installation: python -m venv --help
            pause
            exit /b 1
        )
    )
    echo ✓ Virtual environment created successfully.
) else (
    echo ✓ Virtual environment already exists and is valid.
)
echo.

REM ============================================
REM 4. Activate Virtual Environment with Recovery
REM ============================================
echo [4/7] Activating virtual environment...

call .venv\Scripts\activate.bat
if %ERRORLEVEL% neq 0 (
    echo ⚠ ERROR: Failed to activate virtual environment.
    echo Attempting automatic recovery...
    
    REM Remove corrupted venv
    rmdir /s /q .venv 2>nul
    timeout /t 1 /nobreak >nul
    
    REM Recreate venv
    echo Recreating virtual environment...
    python -m venv .venv
    if %ERRORLEVEL% neq 0 (
        echo ❌ ERROR: Failed to recreate virtual environment.
        echo.
        echo Please try the following:
        echo 1. Manually delete the .venv folder
        echo 2. Run this script again
        echo 3. If problem persists, reinstall Python
        pause
        exit /b 1
    )
    
    REM Try activation again
    call .venv\Scripts\activate.bat
    if %ERRORLEVEL% neq 0 (
        echo ❌ ERROR: Virtual environment activation failed after recreation.
        echo.
        echo This is a critical error. Please:
        echo 1. Check Python installation integrity
        echo 2. Verify you have write permissions in this directory
        echo 3. Try running as Administrator
        pause
        exit /b 1
    )
    
    echo ✓ Virtual environment recovered and activated.
) else (
    echo ✓ Virtual environment activated.
)
echo.

REM ============================================
REM 5. Install Dependencies with Retry Logic
REM ============================================
echo [5/7] Installing dependencies...

REM Check if requirements.txt exists
if not exist "requirements.txt" (
    echo ❌ ERROR: requirements.txt not found.
    echo.
    echo Please ensure you have extracted the complete application package.
    echo The requirements.txt file should be in the same directory as this script.
    echo.
    echo Current directory: %CD%
    pause
    exit /b 1
)

REM Check if dependencies are already installed by testing key packages
python -c "import streamlit, httpx, pydantic" >nul 2>&1
if %ERRORLEVEL% equ 0 (
    echo ✓ Dependencies already installed. Skipping installation...
) else (
    echo Installing dependencies from requirements.txt...
    echo This may take a few minutes on first run...
    echo.
    
    REM Upgrade pip first with retry
    set PIP_UPGRADE_RETRY=0
    :PIP_UPGRADE_RETRY_LOOP
    python -m pip install --upgrade pip --quiet
    if %ERRORLEVEL% neq 0 (
        set /a PIP_UPGRADE_RETRY+=1
        if !PIP_UPGRADE_RETRY! lss 3 (
            set /a DELAY=!PIP_UPGRADE_RETRY! * 2
            echo ⚠ Pip upgrade failed. Retrying in !DELAY! seconds... (Attempt !PIP_UPGRADE_RETRY!/3^)
            timeout /t !DELAY! /nobreak >nul
            goto PIP_UPGRADE_RETRY_LOOP
        ) else (
            echo ⚠ WARNING: Failed to upgrade pip. Continuing with current version...
        )
    )
    
    REM Install dependencies with exponential backoff retry
    set DEP_INSTALL_RETRY=0
    :DEP_INSTALL_RETRY_LOOP
    pip install -r requirements.txt --quiet
    
    if %ERRORLEVEL% neq 0 (
        set /a DEP_INSTALL_RETRY+=1
        if !DEP_INSTALL_RETRY! lss 3 (
            REM Exponential backoff: 2, 4, 8 seconds
            set /a DELAY=!DEP_INSTALL_RETRY! * 2
            echo ⚠ Dependency installation failed. Retrying in !DELAY! seconds... (Attempt !DEP_INSTALL_RETRY!/3^)
            timeout /t !DELAY! /nobreak >nul
            goto DEP_INSTALL_RETRY_LOOP
        ) else (
            echo ❌ ERROR: Dependency installation failed after 3 attempts.
            echo.
            echo Possible causes:
            echo - No internet connection (check: ping pypi.org^)
            echo - PyPI server unavailable (try again later^)
            echo - Incompatible package versions (check Python version^)
            echo - Firewall blocking pip (check firewall settings^)
            echo - Proxy configuration needed (set HTTP_PROXY/HTTPS_PROXY^)
            echo.
            echo Troubleshooting steps:
            echo 1. Check internet: ping pypi.org
            echo 2. Try manual install: pip install streamlit
            echo 3. Check proxy settings if behind corporate firewall
            echo 4. Try with verbose output: pip install -r requirements.txt -v
            echo.
            echo If behind a proxy, set these environment variables:
            echo   set HTTP_PROXY=http://proxy.example.com:8080
            echo   set HTTPS_PROXY=http://proxy.example.com:8080
            pause
            exit /b 1
        )
    )
    
    echo ✓ Dependencies installed successfully.
)
echo.

REM ============================================
REM 6. Verify Application Structure
REM ============================================
echo [6/7] Verifying application structure...

REM Check for critical files
set STRUCTURE_VALID=1

if not exist "app\launcher.py" (
    echo ❌ ERROR: app\launcher.py not found
    set STRUCTURE_VALID=0
)

if not exist "app\engine\app.py" (
    echo ❌ ERROR: app\engine\app.py not found
    set STRUCTURE_VALID=0
)

if not exist "requirements.txt" (
    echo ❌ ERROR: requirements.txt not found
    set STRUCTURE_VALID=0
)

if %STRUCTURE_VALID% equ 0 (
    echo.
    echo ❌ ERROR: Application structure is incomplete.
    echo.
    echo Please ensure you have extracted the complete application package.
    echo Required files are missing from the installation.
    echo.
    echo Expected structure:
    echo   app\launcher.py
    echo   app\engine\app.py
    echo   requirements.txt
    echo   config\
    pause
    exit /b 1
)

echo ✓ Application structure verified.
echo.

REM ============================================
REM 7. Launch Application
REM ============================================
echo [7/7] Launching application...
echo.
echo ========================================
echo Application is starting...
echo ========================================
echo.
echo The Streamlit UI will open in your default browser.
echo To stop the application, close this window or press Ctrl+C.
echo.
echo If the application fails to start:
echo - Check logs in the logs\ directory
echo - Verify config files in the config\ directory
echo - Ensure no other instance is running
echo.

REM Launch the application
python app\launcher.py

REM Capture exit code
set APP_EXIT_CODE=%ERRORLEVEL%

echo.
echo ========================================
echo Application has stopped.
echo ========================================

REM Check exit code and provide feedback
if %APP_EXIT_CODE% neq 0 (
    echo.
    echo ⚠ WARNING: Application exited with error code: %APP_EXIT_CODE%
    echo.
    echo Common exit codes:
    echo   1 - Configuration error or validation failure
    echo   2 - Missing dependencies or import error
    echo   3 - Port already in use
    echo   130 - User interrupted (Ctrl+C^)
    echo.
    echo Troubleshooting:
    echo - Check logs\ directory for error details
    echo - Verify config\config.json is valid JSON
    echo - Ensure port 8501 is not in use
    echo - Try deleting .venv and running again
    echo.
)

pause
exit /b %APP_EXIT_CODE%
