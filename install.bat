@echo off
REM Stoxxo Trading Application - One-Time Installation
REM Run this ONCE to set up the application

REM Ensure window stays open on error
if not "%1"=="admin" (
    start "" /wait cmd /c "%~f0" admin
    exit /b
)

setlocal enabledelayedexpansion

cls
echo ========================================
echo Stoxxo Trading Application
echo ONE-TIME INSTALLATION
echo ========================================
echo.
echo This installer will:
echo   1. Check/Install Python 3.11
echo   2. Create virtual environment
echo   3. Install all dependencies
echo   4. Configure the application
echo.
echo After installation, use run_windows.bat to start the app.
echo.
pause
cls

REM ============================================
REM Step 1: Installation Method Choice
REM ============================================
echo ========================================
echo Installation Method
echo ========================================
echo.
echo How would you like to install Python?
echo.
echo [1] Automatic - Download and install Python automatically (Recommended)
echo [2] Manual    - I will install Python myself
echo [3] Skip      - Python is already installed
echo.
set /p INSTALL_METHOD="Enter your choice (1, 2, or 3): "
echo.

if "%INSTALL_METHOD%"=="1" goto :auto_install
if "%INSTALL_METHOD%"=="2" goto :manual_install
if "%INSTALL_METHOD%"=="3" goto :check_python
echo Invalid choice. Defaulting to automatic installation...
timeout /t 2 >nul
goto :auto_install

REM ============================================
REM Auto Installation Path
REM ============================================
:auto_install
cls
echo ========================================
echo Automatic Python Installation
echo ========================================
echo.

REM First check if Python already exists
where python >nul 2>&1
if %ERRORLEVEL% equ 0 (
    echo [OK] Python is already installed!
    python --version
    echo.
    echo Skipping Python installation...
    timeout /t 2 >nul
    goto :check_python
)

echo Downloading Python 3.11 installer...
echo This may take 2-5 minutes depending on your internet speed.
echo.

REM Create temp directory
set TEMP_DIR=%TEMP%\stoxxo_install
if not exist "%TEMP_DIR%" mkdir "%TEMP_DIR%"

REM Download Python installer
set PYTHON_INSTALLER=%TEMP_DIR%\python-3.11-installer.exe
set PYTHON_URL=https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe

echo Downloading from: %PYTHON_URL%
echo.
echo Please wait...
echo.

REM Create temporary PowerShell script
set PS_SCRIPT=%TEMP_DIR%\download.ps1
(
echo $ProgressPreference = 'SilentlyContinue'
echo Write-Host "Starting download..." -ForegroundColor Yellow
echo try {
echo     $webClient = New-Object System.Net.WebClient
echo     $webClient.DownloadFile^('%PYTHON_URL%', '%PYTHON_INSTALLER%'^)
echo     if ^(Test-Path '%PYTHON_INSTALLER%'^) {
echo         $size = ^(Get-Item '%PYTHON_INSTALLER%'^).Length
echo         $sizeMB = [math]::Round^($size/1MB, 2^)
echo         Write-Host "[OK] Download completed! ^($sizeMB MB^)" -ForegroundColor Green
echo         exit 0
echo     } else {
echo         Write-Host "[ERROR] Download failed - file not found!" -ForegroundColor Red
echo         exit 1
echo     }
echo } catch {
echo     Write-Host "[ERROR] Download failed: $^($_.Exception.Message^)" -ForegroundColor Red
echo     exit 1
echo }
) > "%PS_SCRIPT%"

REM Execute PowerShell script
powershell -ExecutionPolicy Bypass -File "%PS_SCRIPT%"
set DOWNLOAD_RESULT=%ERRORLEVEL%

REM Clean up PowerShell script
del /f /q "%PS_SCRIPT%" 2>nul

if %DOWNLOAD_RESULT% neq 0 (
    echo.
    echo [ERROR] Failed to download Python installer.
    echo.
    echo Please check your internet connection and try again.
    echo Or choose manual installation option.
    echo.
    pause
    exit /b 1
)

echo.
echo Installing Python 3.11...
echo.
echo NOTE: Installing silently with these options:
echo   - Install for current user only
echo   - Add Python to PATH automatically
echo   - Include pip package manager
echo.
echo This may take a few minutes...
echo.

REM Try silent installation first
start /wait "" "%PYTHON_INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_pip=1

if %ERRORLEVEL% neq 0 (
    echo.
    echo [WARNING] Silent installation may have failed.
    echo Opening interactive installer as backup...
    echo.
    echo IMPORTANT: Please check "Add Python to PATH" during installation!
    echo.
    pause
    start /wait "" "%PYTHON_INSTALLER%"
)

echo.
echo [OK] Python installation completed!
echo.
echo Cleaning up...
del /f /q "%PYTHON_INSTALLER%" 2>nul
rmdir /q "%TEMP_DIR%" 2>nul

echo.
echo ========================================
echo Python Installed Successfully!
echo ========================================
echo.
echo IMPORTANT: Restarting script to detect Python...
echo The script will close and reopen in 3 seconds...
echo.
timeout /t 3 >nul

REM Restart this script to pick up new PATH
start "" cmd /c "%~f0" admin
exit /b 0

REM ============================================
REM Manual Installation Path
REM ============================================
:manual_install
cls
echo ========================================
echo Manual Python Installation
echo ========================================
echo.
echo Please follow these steps:
echo.
echo 1. Open your browser and go to:
echo    https://www.python.org/downloads/
echo.
echo 2. Download Python 3.11 or higher for Windows
echo.
echo 3. Run the installer
echo.
echo 4. [CRITICAL] Check "Add Python to PATH" during installation!
echo.
echo 5. Complete the installation
echo.
echo 6. Come back here and press any key to continue...
echo.
pause
cls
goto :check_python

REM ============================================
REM Check Python Installation
REM ============================================
:check_python
cls
echo ========================================
echo Checking Python Installation
echo ========================================
echo.

where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python is not found in PATH.
    echo.
    echo This means either:
    echo   - Python is not installed
    echo   - Python was not added to PATH during installation
    echo.
    echo Solutions:
    echo   1. Restart this script and choose automatic installation
    echo   2. Reinstall Python and check "Add Python to PATH"
    echo   3. Restart your computer and try again
    echo.
    pause
    exit /b 1
)

echo [OK] Python found!
python --version
echo.

REM Validate Python version
for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
for /f "tokens=1,2 delims=." %%a in ("%PYTHON_VERSION%") do (
    set PYTHON_MAJOR=%%a
    set PYTHON_MINOR=%%b
)

if %PYTHON_MAJOR% lss 3 (
    echo [ERROR] Python 3.11+ required. Found: %PYTHON_VERSION%
    echo Please upgrade Python and run this installer again.
    pause
    exit /b 1
)

if %PYTHON_MAJOR% equ 3 (
    if %PYTHON_MINOR% lss 11 (
        echo [ERROR] Python 3.11+ required. Found: %PYTHON_VERSION%
        echo Please upgrade Python and run this installer again.
        pause
        exit /b 1
    )
)

echo [OK] Python version %PYTHON_VERSION% is compatible
echo.
timeout /t 2 >nul

REM ============================================
REM Create Virtual Environment
REM ============================================
cls
echo ========================================
echo Setting Up Virtual Environment
echo ========================================
echo.

if exist ".venv\" (
    echo Virtual environment already exists.
    echo.
    set /p RECREATE="Do you want to recreate it? (y/n): "
    if /i "!RECREATE!"=="y" (
        echo.
        echo Removing old virtual environment...
        rmdir /s /q .venv 2>nul
        echo Creating new virtual environment...
        python -m venv .venv
    ) else (
        echo.
        echo Using existing virtual environment...
    )
) else (
    echo Creating virtual environment...
    python -m venv .venv
    if %ERRORLEVEL% neq 0 (
        echo [ERROR] Failed to create virtual environment
        pause
        exit /b 1
    )
)

echo [OK] Virtual environment ready
echo.
timeout /t 1 >nul

REM ============================================
REM Activate Virtual Environment
REM ============================================
echo ========================================
echo Activating Virtual Environment
echo ========================================
echo.

call .venv\Scripts\activate.bat
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Failed to activate virtual environment
    pause
    exit /b 1
)

echo [OK] Virtual environment activated
echo.
timeout /t 1 >nul

REM ============================================
REM Upgrade pip
REM ============================================
echo ========================================
echo Upgrading pip
echo ========================================
echo.

python -m pip install --upgrade pip --quiet
if %ERRORLEVEL% neq 0 (
    echo [WARNING] Failed to upgrade pip, continuing anyway...
) else (
    echo [OK] Pip upgraded
)

echo.
timeout /t 1 >nul

REM ============================================
REM Install Dependencies
REM ============================================
cls
echo ========================================
echo Installing Dependencies
echo ========================================
echo.

if not exist "requirements.txt" (
    echo [ERROR] requirements.txt not found
    echo Please ensure you're running this from the application directory.
    pause
    exit /b 1
)

echo Installing packages from requirements.txt...
echo This may take 5-10 minutes on first installation...
echo.
echo Please be patient, you'll see progress below:
echo.

python -m pip install -r requirements.txt

if %ERRORLEVEL% neq 0 (
    echo.
    echo [ERROR] Failed to install dependencies
    echo.
    echo Please check the error messages above.
    echo You may need to:
    echo   - Check your internet connection
    echo   - Disable antivirus temporarily
    echo   - Run as administrator
    echo.
    pause
    exit /b 1
)

echo.
echo [OK] All dependencies installed successfully!
echo.
timeout /t 2 >nul

REM ============================================
REM Create Directories
REM ============================================
echo ========================================
echo Setting Up Directories
echo ========================================
echo.

if not exist "config" mkdir config
if not exist "config\samples" mkdir config\samples
if not exist "database" mkdir database
if not exist "logs" mkdir logs
if not exist "data" mkdir data

echo [OK] Directories created
echo.
timeout /t 1 >nul

REM ============================================
REM Installation Complete
REM ============================================
call deactivate 2>nul

cls
echo.
echo ========================================
echo INSTALLATION COMPLETE!
echo ========================================
echo.
echo [OK] Python %PYTHON_VERSION% installed
echo [OK] Virtual environment created
echo [OK] All dependencies installed
echo [OK] Application configured
echo.
echo ========================================
echo Next Steps
echo ========================================
echo.
echo To start the application, run:
echo.
echo    run_windows.bat
echo.
echo Or simply double-click run_windows.bat
echo.
echo ========================================
echo.
echo Would you like to start the application now?
echo.
set /p START_NOW="Start application? (y/n): "

if /i "%START_NOW%"=="y" (
    echo.
    echo Starting application...
    echo.
    call run_windows.bat
) else (
    echo.
    echo Installation complete. Run run_windows.bat when ready.
    echo.
    pause
)