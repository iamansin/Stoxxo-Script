@echo off
REM Stoxxo Trading Application - Windows Launcher with Auto Python Install
REM This script automatically downloads and installs Python if not found

setlocal enabledelayedexpansion

echo ========================================
echo Stoxxo Trading Application Launcher
echo ========================================
echo.

REM ============================================
REM 1. Check Python Installation
REM ============================================
echo [1/8] Checking Python installation...

where python >nul 2>&1
if %ERRORLEVEL% equ 0 (
    echo ✓ Python found: 
    python --version
    goto :check_version
)

REM Python not found - offer to install
echo.
echo ❌ Python is not installed or not in PATH.
echo.
echo This application requires Python 3.11 or higher to run.
echo.
echo Would you like to automatically download and install Python?
echo.
echo Options:
echo   [1] Yes - Download and install Python 3.11 automatically (Recommended)
echo   [2] No  - I will install Python manually
echo.
set /p INSTALL_CHOICE="Enter your choice (1 or 2): "

if "%INSTALL_CHOICE%"=="1" goto :auto_install_python
if "%INSTALL_CHOICE%"=="2" goto :manual_install_instructions

echo Invalid choice. Exiting...
pause
exit /b 1

:auto_install_python
echo.
echo ========================================
echo Automatic Python Installation
echo ========================================
echo.
echo Downloading Python 3.11 installer...
echo This may take a few minutes depending on your internet speed.
echo.

REM Create temp directory for download
set TEMP_DIR=%TEMP%\stoxxo_python_install
if not exist "%TEMP_DIR%" mkdir "%TEMP_DIR%"

REM Download Python 3.11 installer using PowerShell
set PYTHON_INSTALLER=%TEMP_DIR%\python-3.11-installer.exe
set PYTHON_URL=https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe

echo Downloading from: %PYTHON_URL%
echo.

powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -Uri '%PYTHON_URL%' -OutFile '%PYTHON_INSTALLER%'; if ($?) {Write-Host 'Download completed successfully!' -ForegroundColor Green} else {Write-Host 'Download failed!' -ForegroundColor Red; exit 1}}"

if %ERRORLEVEL% neq 0 (
    echo.
    echo ❌ ERROR: Failed to download Python installer.
    echo.
    echo Please check your internet connection and try again.
    echo Alternatively, download Python manually from:
    echo https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

echo.
echo ✓ Download completed!
echo.
echo Installing Python 3.11...
echo.
echo IMPORTANT: The installer will now open.
echo Please ensure you check the box "Add Python to PATH" during installation!
echo.
pause

REM Run Python installer with silent install options
REM /quiet = silent install
REM InstallAllUsers=0 = install for current user only
REM PrependPath=1 = add Python to PATH
REM Include_test=0 = don't include test suite
REM Include_pip=1 = include pip
echo Running installer...
"%PYTHON_INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_pip=1

if %ERRORLEVEL% neq 0 (
    echo.
    echo ⚠ WARNING: Silent installation may have failed.
    echo Trying interactive installation...
    echo.
    echo IMPORTANT: Please check "Add Python to PATH" during installation!
    echo.
    pause
    "%PYTHON_INSTALLER%"
)

echo.
echo ✓ Python installation completed!
echo.
echo Cleaning up temporary files...
del /f /q "%PYTHON_INSTALLER%" 2>nul

echo.
echo ========================================
echo Installation Complete
echo ========================================
echo.
echo Python has been installed successfully!
echo.
echo IMPORTANT: You must restart this script for changes to take effect.
echo.
echo Please:
echo 1. Close this window
echo 2. Open a NEW Command Prompt
echo 3. Run this script again
echo.
echo Press any key to exit...
pause >nul
exit /b 0

:manual_install_instructions
echo.
echo ========================================
echo Manual Python Installation Instructions
echo ========================================
echo.
echo Please follow these steps:
echo.
echo 1. Visit: https://www.python.org/downloads/
echo 2. Download Python 3.11 or higher for Windows
echo 3. Run the installer
echo 4. ⚠ IMPORTANT: Check "Add Python to PATH" during installation
echo 5. Complete the installation
echo 6. Restart this script
echo.
echo After installation, verify by opening Command Prompt and typing:
echo    python --version
echo.
pause
exit /b 1

:check_version
REM ============================================
REM 2. Validate Python Version
REM ============================================
echo.
echo [2/8] Validating Python version...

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
    echo Your Python version is too old.
    echo Please upgrade to Python 3.11 or higher.
    echo.
    pause
    exit /b 1
)

if %PYTHON_MAJOR% equ 3 (
    if %PYTHON_MINOR% lss 11 (
        echo ❌ ERROR: Python 3.11+ required. Found: %PYTHON_VERSION%
        echo.
        echo Your Python version is too old.
        echo Please upgrade to Python 3.11 or higher.
        echo.
        pause
        exit /b 1
    )
)

echo ✓ Python version %PYTHON_VERSION% is compatible
echo.

REM ============================================
REM 3. Check/Create Virtual Environment
REM ============================================
echo [3/8] Setting up virtual environment...

if exist ".venv\" (
    echo ✓ Virtual environment found
) else (
    echo Creating virtual environment...
    python -m venv .venv
    if %ERRORLEVEL% neq 0 (
        echo ❌ ERROR: Failed to create virtual environment
        echo.
        echo This might be due to:
        echo - Insufficient permissions
        echo - Corrupted Python installation
        echo - Antivirus blocking the operation
        echo.
        pause
        exit /b 1
    )
    echo ✓ Virtual environment created
)
echo.

REM ============================================
REM 4. Activate Virtual Environment
REM ============================================
echo [4/8] Activating virtual environment...

call .venv\Scripts\activate.bat
if %ERRORLEVEL% neq 0 (
    echo ❌ ERROR: Failed to activate virtual environment
    echo.
    echo Attempting to recreate virtual environment...
    rmdir /s /q .venv 2>nul
    python -m venv .venv
    call .venv\Scripts\activate.bat
    if %ERRORLEVEL% neq 0 (
        echo ❌ ERROR: Still failed to activate. Please check your Python installation.
        pause
        exit /b 1
    )
)

echo ✓ Virtual environment activated
echo.

REM ============================================
REM 5. Upgrade pip
REM ============================================
echo [5/8] Upgrading pip...

python -m pip install --upgrade pip --quiet
if %ERRORLEVEL% neq 0 (
    echo ⚠ WARNING: Failed to upgrade pip, continuing anyway...
) else (
    echo ✓ Pip upgraded
)
echo.

REM ============================================
REM 6. Install Dependencies
REM ============================================
echo [6/8] Installing dependencies...

if not exist "requirements.txt" (
    echo ❌ ERROR: requirements.txt not found
    echo.
    echo Please ensure you're running this script from the application directory.
    pause
    exit /b 1
)

echo Installing packages from requirements.txt...
echo This may take a few minutes on first run...
echo.

python -m pip install -r requirements.txt --quiet
if %ERRORLEVEL% neq 0 (
    echo ❌ ERROR: Failed to install dependencies
    echo.
    echo Retrying with verbose output...
    python -m pip install -r requirements.txt
    if %ERRORLEVEL% neq 0 (
        echo.
        echo ❌ ERROR: Installation failed. Please check the error messages above.
        pause
        exit /b 1
    )
)

echo ✓ Dependencies installed
echo.

REM ============================================
REM 7. Launch Application
REM ============================================
echo [7/8] Launching application...
echo.
echo Starting Stoxxo Trading Application...
echo The web interface will open in your browser shortly.
echo.
echo ========================================
echo.

python app/launcher.py

REM ============================================
REM 8. Cleanup on Exit
REM ============================================
echo.
echo ========================================
echo Application Closed
echo ========================================
echo.

REM Deactivate virtual environment
call deactivate 2>nul

echo Thank you for using Stoxxo Trading Application!
echo.
pause
