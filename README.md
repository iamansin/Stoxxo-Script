# Stoxxo Order Processing System

A high-performance, portable trading order processor that monitors CSV log files for trading signals and routes orders to multiple platforms (Tradetron/Algotest) with real-time processing and risk management.

## Features

- **Zero-Setup Deployment**: Extract and run - no manual dependency installation required
- **Cross-Platform**: Works on Windows, macOS, and Linux without modification
- **Location Independent**: Install anywhere on your filesystem - all paths are relative
- **Self-Healing**: Automatically detects and repairs corrupted virtual environments
- **Dual Platform Support**: Route orders to Tradetron and/or Algotest simultaneously
- **Real-Time Processing**: Asynchronous file monitoring with instant signal detection
- **Risk Management**: Configurable trading hours, position limits, and multipliers
- **Web-Based UI**: Streamlit interface for configuration and system control
- **Comprehensive Logging**: Structured logs with correlation IDs for order tracking
- **Database Persistence**: SQLite-based order book with automatic backup

## System Requirements

### Minimum Requirements

- **Python**: 3.11 or higher
- **Operating System**: 
  - Windows 10 or later
  - macOS 10.15 (Catalina) or later
  - Linux (any modern distribution with Python 3.11+)
- **RAM**: 2 GB minimum, 4 GB recommended
- **Disk Space**: 500 MB for application and dependencies
- **Network**: Internet connection for initial dependency installation

### Python Installation

**Windows:**
1. Download Python 3.11+ from [python.org](https://www.python.org/downloads/)
2. Run installer and check "Add Python to PATH"
3. Verify installation: `python --version`

**macOS:**
```bash
# Using Homebrew
brew install python@3.11

# Verify installation
python3 --version
```

**Linux (Ubuntu/Debian):**
```bash
# Install Python 3.11
sudo apt update
sudo apt install python3.11 python3.11-venv python3-pip

# Verify installation
python3 --version
```

## Installation

### Quick Start

1. **Extract the Package**
   ```bash
   # Extract to your desired location
   unzip stoxxo-trading-app.zip
   # or
   tar -xzf stoxxo-trading-app.tar.gz
   ```

2. **Navigate to Directory**
   ```bash
   cd stoxxo-trading-app
   ```

3. **Run the Launcher**
   
   **Windows:**
   ```cmd
   run_windows.bat
   ```
   
   **macOS/Linux:**
   ```bash
   chmod +x run_unix.sh  # First time only
   ./run_unix.sh
   ```

That's it! The launcher will:
- Check for Python installation
- Create a virtual environment (`.venv`)
- Install all dependencies automatically
- Launch the Streamlit UI
- You can then start the backend engine from the UI

### What Happens on First Run

1. **Environment Setup**: The launcher creates an isolated Python virtual environment
2. **Dependency Installation**: All required packages are installed from `requirements.txt`
3. **Directory Creation**: Required directories (`logs/`, `database/`, `data/`) are created
4. **Configuration Initialization**: Default configuration files are generated if missing
5. **UI Launch**: The Streamlit web interface opens in your default browser

### Subsequent Runs

On subsequent runs, the launcher:
- Validates the existing virtual environment
- Skips dependency installation (faster startup)
- Launches directly to the UI

If the virtual environment becomes corrupted, the launcher automatically detects and recreates it.

## Usage

### Starting the Application

1. **Launch the UI**
   - Run the appropriate launcher script for your platform
   - The Streamlit UI will open in your browser (typically `http://localhost:8501`)

2. **Configure Trading Platforms**
   - Navigate to the configuration section in the UI
   - Enter your Tradetron/Algotest API credentials
   - Configure trading strategies and symbol mappings

3. **Start the Backend Engine**
   - Click "Start Backend" in the UI
   - The order processing engine will begin monitoring log files
   - Status indicators show when the engine is running

4. **Monitor Operations**
   - View real-time order status in the UI
   - Check logs in the `logs/` directory
   - Review order history in the database

### Stopping the Application

**Graceful Shutdown (Recommended):**

1. **Stop Backend Engine:**
   - Go to "System Control" tab in the UI
   - Click "Stop Backend Engine" button
   - Wait for confirmation message

2. **Stop Streamlit UI:**
   - Press `Ctrl+C` in the terminal
   - Wait for "Application stopped by user" message

**What Happens During Shutdown:**
- Backend receives graceful shutdown signal (SIGTERM)
- Completes in-flight orders (up to 10 seconds timeout)
- Saves all state to database
- Closes file handles and network connections
- Removes PID from tracking file (`app.pid`)
- If timeout exceeded, forced termination (SIGKILL) is used

**Emergency Shutdown:**
If the application becomes unresponsive, you can force-kill processes:
- Windows: `taskkill /F /IM python.exe`
- macOS/Linux: `pkill -9 python`

After emergency shutdown, the next startup will automatically detect and clean up any zombie processes.

**📖 For detailed instructions, see [USER_GUIDE.md](USER_GUIDE.md)**

### Trading Signal Format

Place CSV files in the `logs/` directory with this format:

```csv
timestamp,symbol,action,quantity,price,strategy
2024-12-01 09:30:00,NIFTY24DEC21000CE,BUY,50,125.50,IronCondor
2024-12-01 10:15:00,BANKNIFTY24DEC45000PE,SELL,25,200.75,Straddle
```

**Fields:**
- `timestamp`: Order time (YYYY-MM-DD HH:MM:SS)
- `symbol`: Trading symbol (must match config mappings)
- `action`: BUY or SELL
- `quantity`: Number of contracts/shares
- `price`: Order price (optional, use 0 for market orders)
- `strategy`: Strategy name (must match config.yaml)

## Configuration Guide

### System Configuration (`config/config.json`)

```json
{
  "MAX_WORKERS": 4,              // Concurrent order processing threads
  "QUEUE_SIZE": 10000,           // Maximum pending orders in queue
  "BATCH_SIZE": 50,              // Orders processed per batch
  "LOG_PATH": "logs",            // Directory to monitor for CSV files
  "LOG_FILE_PATTERN": "*.csv",   // File pattern to watch
  "RETRY_ATTEMPTS": 3,           // Failed order retry count
  "RETRY_DELAY": 1.0,            // Seconds between retries
  "PROCESSING_TIMEOUT": 30,      // Order processing timeout (seconds)
  "YAML_PATH": "config/config.yaml",  // Strategy configuration file
  "ORDER_BOOK_DB_PATH": "database/order_book.db",  // Database location
  
  // Platform Toggles
  "ENABLE_TRADETRON": false,     // Enable Tradetron integration
  "ENABLE_ALGOTEST": true,       // Enable Algotest integration
  
  // Trading Hours
  "allowed_weekdays": [0,1,2,3,4],  // 0=Monday, 6=Sunday
  "trading_start_time": "09:15",    // Market open time
  "trading_end_time": "15:30",      // Market close time
  "enable_premarket": true,         // Allow pre-market trading
  "premarket_start": "09:00",       // Pre-market start time
  "enable_postmarket": true,        // Allow post-market trading
  "postmarket_end": "16:00",        // Post-market end time
  
  // Communication
  "ZEROMQ_ADDRESS": "tcp://127.0.0.1:5555"  // Internal messaging address
}
```

### Strategy Configuration (`config/config.yaml`)

```yaml
strategies:
  IronCondor:
    multiplier: 1.5          # Position size multiplier
    max_position: 100        # Maximum position size
    platforms:
      - algotest             # Route to Algotest
    
  Straddle:
    multiplier: 2.0
    max_position: 50
    platforms:
      - tradetron            # Route to Tradetron
      - algotest             # Route to both platforms

symbol_mappings:
  NIFTY24DEC21000CE: "NIFTY 21000 CE"
  BANKNIFTY24DEC45000PE: "BANKNIFTY 45000 PE"
```

### Platform Configuration

**Algotest Configuration:**
```json
"ALGOTEST_CONFIG": {
  "TIMEOUT": 10,                    // API timeout (seconds)
  "BASE_URL": "https://api.algotest.in",
  "METHOD": "POST",
  "RATE_LIMITER_ACTIVE": false,     // Enable rate limiting
  "RATE_LIMIT": 10,                 // Requests per period
  "RATE_LIMIT_PERIOD": 60,          // Period in seconds
  "GROUPING_ENABLED": false,        // Group orders together
  "GROUP_LIMIT": 5,                 // Orders per group
  "ORDER_DELAY_SECONDS": 0.0        // Delay between orders
}
```

**Tradetron Configuration:**
```json
"TRADETRON_CONFIG": {
  "webhook_url": "https://tradetron.tech/api/v1/webhooks/your-webhook-id",
  "api_key": "your-api-key-here",
  "timeout": 10
}
```

### Authentication (`config/auth_config.json`)

```json
{
  "username": "admin",
  "password_hash": "$2b$12$..."  // bcrypt hash
}
```

**To generate password hash:**
```python
import bcrypt
password = "your-password"
hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
print(hash.decode())
```

## Architecture Overview

### System Components

```
┌─────────────────────────────────────────────────────────────┐
│                        User Interface                        │
│                    (Streamlit Web UI)                        │
│  - Configuration Management                                  │
│  - Backend Control (Start/Stop)                             │
│  - Order Monitoring                                          │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ├─> Process Management
                         │   (PID tracking, lifecycle control)
                         │
┌────────────────────────▼────────────────────────────────────┐
│                   Backend Engine                             │
│              (Order Processing System)                       │
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐ │
│  │ File Monitor │───>│ Order Queue  │───>│  Processor   │ │
│  │  (Watchdog)  │    │   (Async)    │    │ (AsyncIO)    │ │
│  └──────────────┘    └──────────────┘    └──────┬───────┘ │
│                                                   │          │
│  ┌──────────────┐    ┌──────────────┐           │          │
│  │ Order Book   │<───│ Cache Manager│<──────────┘          │
│  │  (SQLite)    │    │   (Memory)   │                      │
│  └──────────────┘    └──────────────┘                      │
│                                                              │
│  ┌──────────────┐    ┌──────────────┐                      │
│  │  Tradetron   │    │  Algotest    │                      │
│  │   Adapter    │    │   Adapter    │                      │
│  └──────┬───────┘    └──────┬───────┘                      │
└─────────┼────────────────────┼──────────────────────────────┘
          │                    │
          ▼                    ▼
    [Tradetron API]      [Algotest API]
```

### Data Flow

1. **Signal Detection**: Watchdog monitors `logs/` directory for new CSV entries
2. **Parsing**: CSV rows are parsed into Order objects with validation
3. **Queueing**: Valid orders are added to async processing queue
4. **Validation**: Trading hours, position limits, and risk checks applied
5. **Routing**: Orders routed to configured platforms (Tradetron/Algotest)
6. **Execution**: Platform adapters submit orders via HTTP APIs
7. **Tracking**: Order status and responses stored in SQLite database
8. **Retry Logic**: Failed orders retried with exponential backoff

### Directory Structure

```
stoxxo-trading-app/
├── app/                    # Application code
│   ├── launcher.py         # Entry point
│   ├── ui/                 # Streamlit UI
│   ├── engine/             # Backend engine
│   │   └── core/           # Core processing logic
│   └── utils/              # Utilities (path resolution, validation)
├── config/                 # Configuration files
│   ├── config.json         # System config
│   ├── config.yaml         # Strategy config
│   ├── auth_config.json    # Authentication
│   └── samples/            # Sample configs
├── database/               # SQLite database
├── logs/                   # Application logs (auto-created)
├── data/                   # User data (auto-created)
├── .venv/                  # Virtual environment (auto-created)
├── run_windows.bat         # Windows launcher
├── run_unix.sh             # Unix launcher
├── requirements.txt        # Python dependencies
└── README.md               # This file
```

## Troubleshooting

### Common Issues

#### 1. "Python is not installed" Error

**Problem**: Launcher cannot find Python executable

**Solution**:
- **Windows**: Reinstall Python and check "Add Python to PATH"
- **macOS/Linux**: Install Python 3.11+ using package manager
- Verify: `python --version` (Windows) or `python3 --version` (Unix)

#### 2. "Python version incompatible" Warning

**Problem**: Python version is below 3.11

**Solution**:
- Download and install Python 3.11 or higher from [python.org](https://www.python.org/downloads/)
- On Linux: `sudo apt install python3.11`
- On macOS: `brew install python@3.11`

#### 3. Virtual Environment Creation Failed

**Problem**: Cannot create `.venv` directory

**Solution**:
- Check disk space: Ensure at least 500 MB available
- Check permissions: Ensure write access to application directory
- On Linux: Install `python3-venv` package
  ```bash
  sudo apt install python3.11-venv
  ```

#### 4. Dependency Installation Failed

**Problem**: `pip install` fails during setup

**Solution**:
- Check internet connection
- Try manual installation:
  ```bash
  .venv/Scripts/activate  # Windows
  source .venv/bin/activate  # Unix
  pip install --upgrade pip
  pip install -r requirements.txt
  ```
- If specific package fails, check for system dependencies (e.g., build tools)

#### 5. "Port already in use" Error

**Problem**: Streamlit cannot bind to port 8501

**Solution**:
- Check for running instances: Look for existing Streamlit processes
- Kill existing process:
  - **Windows**: `taskkill /F /IM streamlit.exe`
  - **Unix**: `pkill -f streamlit`
- Or change port in launcher (edit `app/launcher.py`, modify Streamlit port)

#### 6. Backend Engine Won't Start

**Problem**: "Start Backend" button doesn't work

**Solution**:
- Check logs in `logs/` directory for error messages
- Verify `config/config.json` is valid JSON (use JSON validator)
- Ensure database directory is writable
- Check PID file: Delete `app.pid` if stale
- Restart the entire application

#### 7. Orders Not Processing

**Problem**: CSV files detected but orders not submitted

**Solution**:
- Verify CSV format matches expected structure
- Check trading hours configuration in `config.json`
- Ensure `allowed_weekdays` includes current day (0=Monday, 6=Sunday)
- Verify platform credentials in configuration
- Check platform adapter logs for API errors

#### 8. Database Locked Error

**Problem**: "Database is locked" message in logs

**Solution**:
- Stop all running instances of the application
- Delete WAL file: `database/order_book.db-wal`
- Restart application
- If persists, backup and recreate database:
  ```bash
  cp database/order_book.db database/order_book.db.backup
  rm database/order_book.db database/order_book.db-wal
  # Restart application - new database will be created
  ```

#### 9. Configuration Changes Not Applied

**Problem**: Modified config but behavior unchanged

**Solution**:
- Stop the backend engine via UI
- Save configuration changes
- Restart the backend engine
- Configuration is loaded on backend startup, not hot-reloaded

#### 10. Application Crashes on Startup

**Problem**: Application exits immediately after launch

**Solution**:
- Run launcher from terminal to see error messages
- Check Python version: Must be 3.11+
- Verify all configuration files are valid JSON/YAML
- Check file permissions on all directories
- Review `logs/errors.log` for detailed error information
- Try deleting `.venv` and letting launcher recreate it

### Getting Help

If you encounter issues not covered here:

1. **Check Logs**: Review files in `logs/` directory
   - `all.log`: Complete application log
   - `errors.log`: Error messages only
   - `orders.log`: Order processing details

2. **Validate Configuration**: Use online JSON/YAML validators
   - [JSONLint](https://jsonlint.com/) for JSON files
   - [YAML Lint](http://www.yamllint.com/) for YAML files

3. **System Information**: Collect for support requests
   - Operating system and version
   - Python version: `python --version`
   - Error messages from logs
   - Steps to reproduce the issue

## Advanced Configuration

### Custom Log Directory

To monitor a different directory for trading signals:

1. Edit `config/config.json`
2. Change `LOG_PATH` to your desired path (relative to app root)
3. Restart backend engine

### Multiple Strategy Configurations

You can maintain multiple strategy files:

1. Create `config/strategy1.yaml`, `config/strategy2.yaml`, etc.
2. Switch between them by updating `YAML_PATH` in `config.json`
3. Restart backend to apply new strategy

### Database Backup

The database is automatically backed up on configuration changes. For manual backup:

```bash
# Create backup
cp database/order_book.db database/order_book.db.backup

# Restore from backup
cp database/order_book.db.backup database/order_book.db
```

### Performance Tuning

For high-volume trading:

- Increase `MAX_WORKERS` (4-8 for most systems)
- Increase `QUEUE_SIZE` (10000-50000)
- Adjust `BATCH_SIZE` (50-200)
- Enable `GROUPING_ENABLED` in Algotest config
- Consider SSD storage for database

## Security Considerations

- **Credentials**: Never commit `auth_config.json` or API keys to version control
- **Passwords**: Always use bcrypt hashed passwords, never plaintext
- **File Permissions**: Restrict config files to owner-only (chmod 600 on Unix)
- **Network**: Use HTTPS for all API communications
- **Logs**: Sanitize logs before sharing - they may contain sensitive data

## License

Proprietary - All rights reserved

## Support

For technical support, contact your system administrator or refer to internal documentation.

---

**Version**: 1.0.0  
**Last Updated**: December 2024
