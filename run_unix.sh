#!/bin/sh
# Stoxxo Trading Application - Unix Launcher (POSIX-compliant)
# This script automatically sets up and launches the trading application
# Compatible with: Linux, macOS, BSD, and other Unix-like systems
# Features: Auto-recovery, stale PID cleanup, exponential backoff for transient errors

set -e  # Exit on error (will be disabled for specific checks)

# Initialize retry counters
RETRY_COUNT=0
MAX_RETRIES=3

echo "========================================"
echo "Stoxxo Trading Application Launcher"
echo "========================================"
echo ""

# ============================================
# 0. Cleanup Stale PID Files
# ============================================
echo "[0/7] Checking for stale PID files..."

if [ -f "app.pid" ]; then
    echo "Found PID file. Checking if process is still running..."
    
    # Read PID from file
    STALE_PID=$(cat app.pid 2>/dev/null || echo "")
    
    if [ -n "$STALE_PID" ]; then
        # Check if process exists and is our app
        if ps -p "$STALE_PID" -o comm= 2>/dev/null | grep -q "python"; then
            # Check if it's actually running app.py
            if ps -p "$STALE_PID" -o args= 2>/dev/null | grep -q "app.py"; then
                echo "⚠ WARNING: Application appears to be already running (PID: $STALE_PID)"
                echo "If this is incorrect, manually delete app.pid and try again."
                echo ""
                exit 1
            else
                echo "Stale PID file detected (process exists but not our app). Cleaning up..."
                rm -f app.pid
                echo "✓ Stale PID file removed."
            fi
        else
            echo "Stale PID file detected (process not running). Cleaning up..."
            rm -f app.pid
            echo "✓ Stale PID file removed."
        fi
    else
        echo "PID file is empty. Cleaning up..."
        rm -f app.pid
        echo "✓ Empty PID file removed."
    fi
else
    echo "✓ No stale PID files found."
fi
echo ""

# ============================================
# 1. Check Python3 Installation
# ============================================
echo "[1/7] Checking Python installation..."

if ! command -v python3 >/dev/null 2>&1; then
    echo "❌ ERROR: Python3 is not installed or not in PATH."
    echo ""
    echo "Please install Python 3.11 or higher:"
    echo "  - Ubuntu/Debian: sudo apt-get install python3 python3-venv python3-pip"
    echo "  - macOS: brew install python@3.11"
    echo "  - Fedora/RHEL: sudo dnf install python3 python3-pip"
    echo "  - Arch Linux: sudo pacman -S python python-pip"
    echo ""
    echo "Troubleshooting:"
    echo "  - Verify installation: which python3"
    echo "  - Check PATH: echo \$PATH"
    echo "  - Restart terminal after installation"
    exit 1
fi

echo "✓ Python found:"
python3 --version
echo ""

# ============================================
# 2. Validate Python Version
# ============================================
echo "[2/7] Validating Python version..."

# Extract Python version (e.g., "3.11.5")
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)

# Check if version is 3.11 or higher
if [ "$PYTHON_MAJOR" -lt 3 ]; then
    echo "❌ ERROR: Python 3.11+ required. Found: $PYTHON_VERSION"
    echo ""
    echo "Please upgrade Python to version 3.11 or higher."
    echo ""
    echo "Current version: $PYTHON_VERSION"
    echo "Required version: 3.11 or higher"
    echo ""
    echo "Installation instructions:"
    echo "  - Ubuntu/Debian: sudo apt-get install python3.11"
    echo "  - macOS: brew install python@3.11"
    echo "  - Fedora: sudo dnf install python3.11"
    echo ""
    echo "After upgrading, you may need to use 'python3.11' instead of 'python3'"
    exit 1
fi

if [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 11 ]; then
    echo "⚠ WARNING: Python 3.11+ recommended. Found: $PYTHON_VERSION"
    echo "The application may not work correctly with older versions."
    echo "Please consider upgrading to Python 3.11 or higher."
    echo ""
fi

echo "✓ Python version OK: $PYTHON_VERSION"
echo ""

# ============================================
# 3. Virtual Environment Setup with Auto-Recovery
# ============================================
echo "[3/7] Setting up virtual environment..."

# Function to check venv validity
check_venv_validity() {
    if [ -f ".venv/bin/python3" ] && [ -f ".venv/bin/pip" ] && [ -f ".venv/bin/activate" ]; then
        # Test if Python executable is functional
        if .venv/bin/python3 --version >/dev/null 2>&1; then
            return 0  # Valid
        fi
    fi
    return 1  # Invalid
}

# Check if virtual environment exists and is valid
if check_venv_validity; then
    echo "✓ Virtual environment already exists and is valid."
else
    if [ -d ".venv" ]; then
        echo "⚠ Detected corrupted virtual environment. Recreating..."
        echo "Removing corrupted venv..."
        rm -rf .venv
        
        # Wait a moment for filesystem to catch up
        sleep 1
    else
        echo "Creating new virtual environment..."
    fi
    
    # Create virtual environment with retry logic
    VENV_CREATE_RETRY=0
    VENV_CREATED=0
    
    while [ $VENV_CREATE_RETRY -lt 3 ] && [ $VENV_CREATED -eq 0 ]; do
        python3 -m venv .venv
        
        if [ $? -eq 0 ]; then
            VENV_CREATED=1
            echo "✓ Virtual environment created successfully."
        else
            VENV_CREATE_RETRY=$((VENV_CREATE_RETRY + 1))
            if [ $VENV_CREATE_RETRY -lt 3 ]; then
                DELAY=$((VENV_CREATE_RETRY * 2))
                echo "⚠ Virtual environment creation failed. Retrying in $DELAY seconds... (Attempt $VENV_CREATE_RETRY/3)"
                sleep $DELAY
            fi
        fi
    done
    
    if [ $VENV_CREATED -eq 0 ]; then
        echo "❌ ERROR: Failed to create virtual environment after 3 attempts."
        echo ""
        echo "Possible causes:"
        echo "  - python3-venv package not installed"
        echo "  - Insufficient disk space (check: df -h)"
        echo "  - Permission issues (check: ls -la)"
        echo "  - Filesystem errors"
        echo ""
        echo "Troubleshooting steps:"
        echo "  1. Install venv package:"
        echo "     - Ubuntu/Debian: sudo apt-get install python3-venv"
        echo "     - Fedora/RHEL: sudo dnf install python3-virtualenv"
        echo "  2. Check disk space: df -h ."
        echo "  3. Check permissions: ls -la"
        echo "  4. Try manual creation: python3 -m venv .venv"
        echo ""
        exit 1
    fi
fi
echo ""

# ============================================
# 4. Activate Virtual Environment with Recovery
# ============================================
echo "[4/7] Activating virtual environment..."

# Source the activation script
if [ -f ".venv/bin/activate" ]; then
    . .venv/bin/activate
    
    # Verify activation worked
    if [ -z "$VIRTUAL_ENV" ]; then
        echo "⚠ WARNING: Activation script ran but VIRTUAL_ENV not set."
        echo "Attempting automatic recovery..."
        
        # Remove corrupted venv
        rm -rf .venv
        sleep 1
        
        # Recreate venv
        echo "Recreating virtual environment..."
        python3 -m venv .venv
        if [ $? -ne 0 ]; then
            echo "❌ ERROR: Failed to recreate virtual environment."
            echo ""
            echo "Please try the following:"
            echo "  1. Manually delete the .venv folder: rm -rf .venv"
            echo "  2. Run this script again"
            echo "  3. If problem persists, reinstall Python"
            exit 1
        fi
        
        # Try activation again
        . .venv/bin/activate
        if [ -z "$VIRTUAL_ENV" ]; then
            echo "❌ ERROR: Virtual environment activation failed after recreation."
            echo ""
            echo "This is a critical error. Please:"
            echo "  1. Check Python installation integrity"
            echo "  2. Verify you have write permissions in this directory"
            echo "  3. Check for filesystem errors"
            exit 1
        fi
        
        echo "✓ Virtual environment recovered and activated."
    else
        echo "✓ Virtual environment activated."
    fi
else
    echo "⚠ ERROR: Failed to find activation script."
    echo "Attempting automatic recovery..."
    
    # Remove corrupted venv
    rm -rf .venv
    sleep 1
    
    # Recreate venv
    echo "Recreating virtual environment..."
    python3 -m venv .venv
    if [ $? -ne 0 ]; then
        echo "❌ ERROR: Virtual environment creation failed after recreation."
        exit 1
    fi
    
    # Try activation again
    . .venv/bin/activate
    if [ -z "$VIRTUAL_ENV" ]; then
        echo "❌ ERROR: Virtual environment activation failed after recreation."
        exit 1
    fi
    
    echo "✓ Virtual environment recovered and activated."
fi
echo ""

# ============================================
# 5. Install Dependencies with Retry Logic
# ============================================
echo "[5/7] Installing dependencies..."

# Check if requirements.txt exists
if [ ! -f "requirements.txt" ]; then
    echo "❌ ERROR: requirements.txt not found."
    echo ""
    echo "Please ensure you have extracted the complete application package."
    echo "The requirements.txt file should be in the same directory as this script."
    echo ""
    echo "Current directory: $(pwd)"
    exit 1
fi

# Check if dependencies are already installed by testing key packages
if python3 -c "import streamlit, httpx, pydantic" >/dev/null 2>&1; then
    echo "✓ Dependencies already installed. Skipping installation..."
else
    echo "Installing dependencies from requirements.txt..."
    echo "This may take a few minutes on first run..."
    echo ""
    
    # Upgrade pip first with retry
    PIP_UPGRADE_RETRY=0
    PIP_UPGRADED=0
    
    while [ $PIP_UPGRADE_RETRY -lt 3 ] && [ $PIP_UPGRADED -eq 0 ]; do
        python3 -m pip install --upgrade pip --quiet
        
        if [ $? -eq 0 ]; then
            PIP_UPGRADED=1
        else
            PIP_UPGRADE_RETRY=$((PIP_UPGRADE_RETRY + 1))
            if [ $PIP_UPGRADE_RETRY -lt 3 ]; then
                DELAY=$((PIP_UPGRADE_RETRY * 2))
                echo "⚠ Pip upgrade failed. Retrying in $DELAY seconds... (Attempt $PIP_UPGRADE_RETRY/3)"
                sleep $DELAY
            else
                echo "⚠ WARNING: Failed to upgrade pip. Continuing with current version..."
            fi
        fi
    done
    
    # Install dependencies with exponential backoff retry
    DEP_INSTALL_RETRY=0
    DEP_INSTALLED=0
    
    while [ $DEP_INSTALL_RETRY -lt 3 ] && [ $DEP_INSTALLED -eq 0 ]; do
        pip install -r requirements.txt --quiet
        
        if [ $? -eq 0 ]; then
            DEP_INSTALLED=1
            echo "✓ Dependencies installed successfully."
        else
            DEP_INSTALL_RETRY=$((DEP_INSTALL_RETRY + 1))
            if [ $DEP_INSTALL_RETRY -lt 3 ]; then
                # Exponential backoff: 2, 4 seconds
                DELAY=$((DEP_INSTALL_RETRY * 2))
                echo "⚠ Dependency installation failed. Retrying in $DELAY seconds... (Attempt $DEP_INSTALL_RETRY/3)"
                sleep $DELAY
            fi
        fi
    done
    
    if [ $DEP_INSTALLED -eq 0 ]; then
        echo "❌ ERROR: Dependency installation failed after 3 attempts."
        echo ""
        echo "Possible causes:"
        echo "  - No internet connection (check: ping pypi.org)"
        echo "  - PyPI server unavailable (try again later)"
        echo "  - Incompatible package versions (check Python version)"
        echo "  - Missing system dependencies (e.g., build tools)"
        echo "  - Firewall blocking pip (check firewall settings)"
        echo "  - Proxy configuration needed"
        echo ""
        echo "Troubleshooting steps:"
        echo "  1. Check internet: ping pypi.org"
        echo "  2. Try manual install: pip install streamlit"
        echo "  3. Install build tools:"
        echo "     - Ubuntu/Debian: sudo apt-get install build-essential python3-dev"
        echo "     - macOS: xcode-select --install"
        echo "     - Fedora: sudo dnf install gcc python3-devel"
        echo "  4. Check proxy settings if behind corporate firewall"
        echo "  5. Try with verbose output: pip install -r requirements.txt -v"
        echo ""
        echo "If behind a proxy, set these environment variables:"
        echo "  export HTTP_PROXY=http://proxy.example.com:8080"
        echo "  export HTTPS_PROXY=http://proxy.example.com:8080"
        exit 1
    fi
fi
echo ""

# ============================================
# 6. Verify Application Structure
# ============================================
echo "[6/7] Verifying application structure..."

# Check for critical files
STRUCTURE_VALID=1

if [ ! -f "app/launcher.py" ]; then
    echo "❌ ERROR: app/launcher.py not found"
    STRUCTURE_VALID=0
fi

if [ ! -f "app/utils/path_resolver.py" ]; then
    echo "❌ ERROR: app/utils/path_resolver.py not found"
    STRUCTURE_VALID=0
fi

if [ ! -f "config_manager.py" ]; then
    echo "❌ ERROR: config_manager.py not found"
    STRUCTURE_VALID=0
fi

if [ $STRUCTURE_VALID -eq 0 ]; then
    echo ""
    echo "❌ ERROR: Application structure is incomplete."
    echo ""
    echo "Please ensure you have extracted the complete application package."
    echo "Required files are missing from the installation."
    echo ""
    echo "Expected structure:"
    echo "  app/launcher.py"
    echo "  app/utils/path_resolver.py"
    echo "  config_manager.py"
    echo "  requirements.txt"
    exit 1
fi

echo "✓ Application structure verified."
echo ""

# ============================================
# 7. Launch Application
# ============================================
echo "[7/7] Launching application..."
echo ""
echo "========================================"
echo "Application is starting..."
echo "========================================"
echo ""
echo "The Streamlit UI will open in your default browser."
echo "To stop the application, press Ctrl+C in this terminal."
echo ""
echo "If the application fails to start:"
echo "  - Check logs in the logs/ directory"
echo "  - Verify config files in the config/ directory"
echo "  - Ensure no other instance is running"
echo ""

# Launch the application
python3 app/launcher.py

# Capture exit code
APP_EXIT_CODE=$?

echo ""
echo "========================================"
echo "Application has stopped."
echo "========================================"

# Check exit code and provide feedback
if [ $APP_EXIT_CODE -ne 0 ]; then
    echo ""
    echo "⚠ WARNING: Application exited with error code: $APP_EXIT_CODE"
    echo ""
    echo "Common exit codes:"
    echo "  1 - Configuration error or validation failure"
    echo "  2 - Missing dependencies or import error"
    echo "  3 - Port already in use"
    echo "  130 - User interrupted (Ctrl+C)"
    echo ""
    echo "Troubleshooting:"
    echo "  - Check logs/ directory for error details"
    echo "  - Verify config/config.json is valid JSON"
    echo "  - Ensure port 8501 is not in use: lsof -i :8501"
    echo "  - Try deleting .venv and running again"
    echo ""
fi

exit $APP_EXIT_CODE
