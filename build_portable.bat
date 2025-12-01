@echo off
REM Stoxxo Trading Application - Portable Distribution Builder
REM This script creates a portable Windows distribution with embedded Python

setlocal enabledelayedexpansion

echo ========================================
echo Stoxxo Portable Distribution Builder
echo ========================================
echo.

REM Configuration
set PYTHON_VERSION=3.11.9
set PYTHON_URL=https://www.python.org/ftp/python/%PYTHON_VERSION%/python-%PYTHON_VERSION%-embed-amd64.zip
set GET_PIP_URL=https://bootstrap.pypa.io/get-pip.py
set DIST_DIR=stoxxo-portable
set BUILD_DIR=build_temp

REM ============================================
REM 1. Check Prerequisites
REM ============================================
echo [1/10] Checking prerequisites...

REM Check if Python is available for building
where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ❌ ERROR: Python is required to build the portable distribution.
    echo Please install Python first, then run this script again.
    pause
    exit /b 1
)

echo ✓ Python found
echo.

REM ============================================
REM 2. Clean Previous Build
REM ============================================
echo [2/10] Cleaning previous build...

if exist "%DIST_DIR%" (
    echo Removing old distribution directory...
    rmdir /s /q "%DIST_DIR%" 2>nul
)

if exist "%BUILD_DIR%" (
    echo Removing old build directory...
    rmdir /s /q "%BUILD_DIR%" 2>nul
)

mkdir "%BUILD_DIR%"
mkdir "%DIST_DIR%"

echo ✓ Build directories prepared
echo.

REM ============================================
REM 3. Download Python Embeddable
REM ============================================
echo [3/10] Downloading Python embeddable package...
echo This may take a few minutes...
echo.

set PYTHON_ZIP=%BUILD_DIR%\python-embed.zip

powershell -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Write-Host 'Downloading Python %PYTHON_VERSION% embeddable...'; Invoke-WebRequest -Uri '%PYTHON_URL%' -OutFile '%PYTHON_ZIP%' -UseBasicParsing; if (Test-Path '%PYTHON_ZIP%') { $size = (Get-Item '%PYTHON_ZIP%').Length; if ($size -gt 1000000) { Write-Host ('✓ Download completed! Size: ' + [math]::Round($size/1MB, 2) + ' MB') -ForegroundColor Green; exit 0 } else { Write-Host '❌ Downloaded file is too small (corrupted)' -ForegroundColor Red; exit 1 } } else { Write-Host '❌ File not created' -ForegroundColor Red; exit 1 } } catch { Write-Host ('❌ Error: ' + $_.Exception.Message) -ForegroundColor Red; exit 1 }"

if %ERRORLEVEL% neq 0 (
    echo.
    echo ❌ ERROR: Failed to download Python embeddable package.
    echo.
    echo Possible causes:
    echo - Internet connection issue
    echo - Firewall/Antivirus blocking
    echo - PowerShell execution policy
    echo.
    echo Manual download option:
    echo 1. Download from: %PYTHON_URL%
    echo 2. Save as: %PYTHON_ZIP%
    echo 3. Run this script again
    echo.
    pause
    exit /b 1
)

echo.

REM ============================================
REM 4. Extract Python
REM ============================================
echo [4/10] Extracting Python...

mkdir "%DIST_DIR%\python"

powershell -Command "Expand-Archive -Path '%PYTHON_ZIP%' -DestinationPath '%DIST_DIR%\python' -Force"

if %ERRORLEVEL% neq 0 (
    echo ❌ ERROR: Failed to extract Python
    pause
    exit /b 1
)

echo ✓ Python extracted
echo.

REM ============================================
REM 5. Configure Python
REM ============================================
echo [5/10] Configuring Python for portable use...

REM Find and modify python._pth file
for %%f in (%DIST_DIR%\python\python*._pth) do (
    echo python311.zip> %%f
    echo .>> %%f
    echo ../Lib/site-packages>> %%f
    echo import site>> %%f
    echo ✓ Configured %%f
)

echo.

REM ============================================
REM 6. Download get-pip
REM ============================================
echo [6/10] Downloading pip installer...

set GET_PIP=%BUILD_DIR%\get-pip.py

powershell -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%GET_PIP_URL%' -OutFile '%GET_PIP%' -UseBasicParsing; if (Test-Path '%GET_PIP%') { Write-Host '✓ Downloaded get-pip.py' -ForegroundColor Green; exit 0 } else { Write-Host '❌ Failed to download get-pip.py' -ForegroundColor Red; exit 1 } } catch { Write-Host ('❌ Error: ' + $_.Exception.Message) -ForegroundColor Red; exit 1 }"

if %ERRORLEVEL% neq 0 (
    echo.
    echo ❌ ERROR: Failed to download get-pip.py
    echo.
    echo Manual download option:
    echo 1. Download from: %GET_PIP_URL%
    echo 2. Save as: %GET_PIP%
    echo 3. Run this script again
    echo.
    pause
    exit /b 1
)

echo.

REM ============================================
REM 7. Install pip
REM ============================================
echo [7/10] Installing pip...

mkdir "%DIST_DIR%\Lib\site-packages"

%DIST_DIR%\python\python.exe %GET_PIP% --target=%DIST_DIR%\Lib\site-packages --no-warn-script-location

if %ERRORLEVEL% neq 0 (
    echo ⚠ WARNING: pip installation had issues, but continuing...
)

echo ✓ Pip installed
echo.

REM ============================================
REM 8. Install Dependencies
REM ============================================
echo [8/10] Installing application dependencies...
echo This may take several minutes...
echo.

if not exist "requirements.txt" (
    echo ❌ ERROR: requirements.txt not found
    echo Please run this script from the application root directory.
    pause
    exit /b 1
)

%DIST_DIR%\python\python.exe -m pip install -r requirements.txt --target=%DIST_DIR%\Lib\site-packages --no-warn-script-location

if %ERRORLEVEL% neq 0 (
    echo.
    echo ❌ ERROR: Failed to install dependencies
    pause
    exit /b 1
)

echo ✓ Dependencies installed
echo.

REM ============================================
REM 9. Copy Application Files
REM ============================================
echo [9/10] Copying application files...

REM Copy application code
xcopy /E /I /Y app "%DIST_DIR%\app\" >nul
echo ✓ Copied app/

REM Copy config samples
xcopy /E /I /Y config\samples "%DIST_DIR%\config\samples\" >nul
echo ✓ Copied config/samples/

REM Create empty directories
mkdir "%DIST_DIR%\database" 2>nul
mkdir "%DIST_DIR%\logs" 2>nul
mkdir "%DIST_DIR%\data" 2>nul
echo ✓ Created data directories

REM Copy documentation
copy README.md "%DIST_DIR%\" >nul 2>&1
copy USER_GUIDE.md "%DIST_DIR%\" >nul 2>&1
copy QUICK_START.md "%DIST_DIR%\" >nul 2>&1
copy requirements.txt "%DIST_DIR%\" >nul 2>&1
echo ✓ Copied documentation

REM Copy .gitkeep files
copy data\.gitkeep "%DIST_DIR%\data\" >nul 2>&1
copy database\.gitkeep "%DIST_DIR%\database\" >nul 2>&1
copy logs\.gitkeep "%DIST_DIR%\logs\" >nul 2>&1

echo.

REM ============================================
REM 10. Create Launcher Scripts
REM ============================================
echo [10/10] Creating launcher scripts...

REM Create portable launcher
(
echo @echo off
echo REM Stoxxo Trading Application - Portable Launcher
echo setlocal
echo.
echo REM Set Python path to bundled Python
echo set PYTHON_HOME=%%~dp0python
echo set PYTHONPATH=%%~dp0Lib\site-packages
echo set PATH=%%PYTHON_HOME%%;%%PATH%%
echo.
echo REM Change to application directory
echo cd /d "%%~dp0"
echo.
echo echo ========================================
echo echo Stoxxo Trading Application
echo echo Portable Edition
echo echo ========================================
echo echo.
echo.
echo REM Launch application
echo "%%PYTHON_HOME%%\python.exe" app\launcher.py
echo.
echo if %%ERRORLEVEL%% neq 0 ^(
echo     echo.
echo     echo ❌ ERROR: Application failed to start
echo     echo.
echo     echo Please check:
echo     echo - All files are present
echo     echo - No antivirus blocking
echo     echo - Sufficient disk space
echo     echo.
echo     pause
echo     exit /b 1
echo ^)
) > "%DIST_DIR%\run.bat"

echo ✓ Created run.bat

REM Create README for portable version
(
echo # Stoxxo Trading Application - Portable Edition
echo.
echo ## Quick Start
echo.
echo 1. Extract this folder to any location
echo 2. Double-click `run.bat`
echo 3. Login with default credentials: admin/admin
echo 4. Start the backend engine from the UI
echo.
echo ## Features
echo.
echo - No installation required
echo - No Python installation needed
echo - Portable - run from USB drive or network share
echo - All dependencies included
echo.
echo ## System Requirements
echo.
echo - Windows 10 or later
echo - 2 GB RAM minimum
echo - 500 MB disk space
echo.
echo ## Documentation
echo.
echo - USER_GUIDE.md - Complete user manual
echo - QUICK_START.md - Quick reference guide
echo - README.md - Full documentation
echo.
echo ## Support
echo.
echo For issues or questions, check the logs/ directory for error messages.
echo.
echo ## Version
echo.
echo Python: %PYTHON_VERSION% ^(embedded^)
echo Build Date: %DATE% %TIME%
) > "%DIST_DIR%\README_PORTABLE.txt"

echo ✓ Created README_PORTABLE.txt
echo.

REM ============================================
REM Cleanup
REM ============================================
echo Cleaning up temporary files...
rmdir /s /q "%BUILD_DIR%" 2>nul
echo ✓ Cleanup complete
echo.

REM ============================================
REM Build Complete
REM ============================================
echo ========================================
echo Build Complete!
echo ========================================
echo.
echo Portable distribution created in: %DIST_DIR%\
echo.
echo Distribution size:
dir "%DIST_DIR%" | find "bytes"
echo.
echo Next steps:
echo 1. Test the portable version by running: %DIST_DIR%\run.bat
echo 2. If it works, compress %DIST_DIR%\ to a ZIP file
echo 3. Distribute the ZIP file to your customers
echo.
echo Customers should:
echo 1. Extract the ZIP file
echo 2. Run run.bat
echo 3. Follow the on-screen instructions
echo.
echo ========================================
echo.
pause
