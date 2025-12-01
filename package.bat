@echo off
REM Windows batch script to create distribution packages
REM Usage: package.bat [version]
REM Example: package.bat 1.0.1

setlocal

REM Default version
set VERSION=1.0.0

REM Use provided version if available
if not "%~1"=="" set VERSION=%~1

echo Creating distribution package version %VERSION%...
echo.

python create_distribution.py %VERSION%

if %ERRORLEVEL% EQU 0 (
    echo.
    echo Distribution package created successfully!
) else (
    echo.
    echo Failed to create distribution package.
    exit /b 1
)

endlocal
