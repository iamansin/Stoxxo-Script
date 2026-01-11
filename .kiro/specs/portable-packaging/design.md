# Design Document: Portable Application Packaging

## Overview

This design transforms the Stoxxo Order Processing System into a fully portable, self-contained distribution that runs on Windows, macOS, and Linux without manual setup. The solution restructures the application into a logical package hierarchy, implements intelligent launcher scripts that handle virtual environment management, converts all file paths to be location-independent, and provides comprehensive error handling and validation.

The key innovation is a two-tier launcher system: platform-specific bootstrap scripts that manage the Python environment, and a Python-based application entry point that handles cross-platform path resolution and component orchestration. This approach ensures users can extract the package anywhere and run it with a single command, while developers maintain a clean, maintainable codebase.

## Architecture

### Package Structure

```
stoxxo-trading-app/
├── run_windows.bat              # Windows launcher
├── run_unix.sh                  # macOS/Linux launcher
├── requirements.txt             # Python dependencies
├── README.md                    # User documentation
├── .venv/                       # Virtual environment (auto-created)
├── app/
│   ├── __init__.py
│   ├── launcher.py              # Main entry point
│   ├── ui/
│   │   ├── __init__.py
│   │   └── config_manager.py   # Streamlit UI
│   ├── engine/
│   │   ├── __init__.py
│   │   ├── app.py              # Backend entry
│   │   └── core/               # Core logic modules
│   │       ├── __init__.py
│   │       ├── main.py
│   │       ├── order_processor.py
│   │       ├── adapters.py
│   │       ├── models.py
│   │       ├── config.py
│   │       ├── cache_manager.py
│   │       ├── order_book.py
│   │       ├── log_listner.py
│   │       ├── zeromq_listener.py
│   │       └── logging_config.py
│   └── utils/
│       ├── __init__.py
│       ├── path_resolver.py    # Portable path handling
│       └── env_validator.py    # Environment validation
├── config/
│   ├── config.json              # System configuration
│   ├── config.yaml              # Strategy configuration
│   ├── auth_config.json         # Authentication
│   └── samples/                 # Sample configs
│       ├── config.json.sample
│       └── config.yaml.sample
├── database/
│   ├── order_book.db            # SQLite database
│   └── order_book.db-wal        # Write-ahead log
├── logs/                        # Application logs (auto-created)
└── data/                        # User data directory (auto-created)
```

### Component Interactions

```
User
  │
  ├─> run_windows.bat / run_unix.sh
  │     │
  │     ├─> Check Python installation
  │     ├─> Create/validate .venv
  │     ├─> Install dependencies
  │     └─> Launch app/launcher.py
  │           │
  │           ├─> Initialize PathResolver
  │           ├─> Validate environment
  │           ├─> Start Streamlit UI (config_manager.py)
  │           │     │
  │           │     └─> User controls backend via UI
  │           │           │
  │           │           ├─> Start Engine: Launch app/engine/app.py
  │           │           │     │
  │           │           │     └─> OrderProcessingSystem
  │           │           │           ├─> OrderBookManager
  │           │           │           ├─> OrderProcessor
  │           │           │           ├─> LogMonitor
  │           │           │           ├─> ZeroMQListener
  │           │           │           └─> Adapters (Tradetron/Algotest)
  │           │           │
  │           │           └─> Stop Engine: Terminate process, cleanup PID
  │           │
  │           └─> Cleanup on exit
```

## Components and Interfaces

### 1. Launcher Scripts

**Windows Launcher (`run_windows.bat`)**
- Validates Python installation using `python --version`
- Creates virtual environment with `python -m venv .venv`
- Activates venv with `.venv\Scripts\activate.bat`
- Installs dependencies with `pip install -r requirements.txt --quiet`
- Launches application with `python app\launcher.py`
- Handles errors with clear messages and pause for user review

**Unix Launcher (`run_unix.sh`)**
- Validates Python3 installation using `python3 --version`
- Creates virtual environment with `python3 -m venv .venv`
- Activates venv with `source .venv/bin/activate`
- Installs dependencies with `pip install -r requirements.txt --quiet`
- Launches application with `python app/launcher.py`
- Uses POSIX-compliant shell syntax for maximum compatibility

### 2. Application Entry Point (`app/launcher.py`)

**Responsibilities:**
- Initialize the PathResolver with application root
- Validate Python version (3.11+)
- Check for required directories and create if missing
- Validate configuration files exist or create defaults
- Launch Streamlit UI with proper working directory
- Handle graceful shutdown and cleanup

**Interface:**
```python
class ApplicationLauncher:
    def __init__(self):
        self.app_root = Path(__file__).resolve().parent.parent
        self.path_resolver = PathResolver(self.app_root)
        
    def validate_environment(self) -> bool:
        """Validate Python version and required directories"""
        
    def ensure_directories(self) -> None:
        """Create required directories if missing"""
        
    def ensure_configs(self) -> None:
        """Create default configs if missing"""
        
    def launch_ui(self) -> None:
        """Launch Streamlit UI"""
        
    def run(self) -> int:
        """Main entry point, returns exit code"""
```

### 3. Path Resolver (`app/utils/path_resolver.py`)

**Responsibilities:**
- Provide centralized path resolution for all components
- Convert relative paths to absolute based on application root
- Handle platform-specific path separators automatically
- Validate paths exist and are accessible

**Interface:**
```python
class PathResolver:
    def __init__(self, app_root: Path):
        self.app_root = app_root
        self.config_dir = app_root / "config"
        self.database_dir = app_root / "database"
        self.logs_dir = app_root / "logs"
        self.data_dir = app_root / "data"
        
    def get_config_path(self, filename: str) -> Path:
        """Resolve config file path"""
        
    def get_database_path(self, filename: str) -> Path:
        """Resolve database file path"""
        
    def get_log_path(self, subdir: str = None) -> Path:
        """Resolve log directory path"""
        
    def ensure_path_exists(self, path: Path, is_dir: bool = True) -> Path:
        """Ensure path exists, create if needed"""
```

### 4. Environment Validator (`app/utils/env_validator.py`)

**Responsibilities:**
- Validate Python version compatibility
- Check for required system libraries
- Validate virtual environment integrity
- Provide actionable error messages

**Interface:**
```python
class EnvironmentValidator:
    @staticmethod
    def check_python_version(min_version: tuple = (3, 11)) -> bool:
        """Check if Python version meets minimum requirement"""
        
    @staticmethod
    def check_venv_integrity(venv_path: Path) -> bool:
        """Validate virtual environment is not corrupted"""
        
    @staticmethod
    def check_dependencies() -> List[str]:
        """Check for missing dependencies, return list of missing packages"""
        
    @staticmethod
    def get_system_info() -> Dict[str, str]:
        """Get system information for debugging"""
```

### 5. Modified Config Manager (`app/ui/config_manager.py`)

**Changes Required:**
- Replace hardcoded paths with PathResolver calls
- Update file loading to use resolved paths
- Modify backend engine launch to use portable paths
- Update PID file location to use app root

**Key Modifications:**
```python
class ConfigManager:
    def __init__(self, path_resolver: PathResolver):
        self.path_resolver = path_resolver
        self.config_json_path = path_resolver.get_config_path("config.json")
        self.config_yaml_path = path_resolver.get_config_path("config.yaml")
        self.pid_file_path = path_resolver.app_root / "app.pid"
        self.auth_json_path = path_resolver.get_config_path("auth_config.json")
```

### 6. Modified Backend Engine (`app/engine/app.py`)

**Changes Required:**
- Accept config path as command-line argument (already implemented)
- Use PathResolver for all file operations
- Ensure database paths are resolved correctly
- Update log paths to use portable resolution

**Key Modifications:**
```python
def load_config_from_json(config_path: str, path_resolver: PathResolver) -> Config:
    """Load configuration with portable path resolution"""
    with open(config_path, 'r') as f:
        config_data = json.load(f)
    
    # Resolve paths using PathResolver
    if 'LOG_PATH' in config_data:
        config_data['LOG_PATH'] = path_resolver.get_log_path(config_data['LOG_PATH'])
    if 'YAML_PATH' in config_data:
        config_data['YAML_PATH'] = path_resolver.get_config_path(config_data['YAML_PATH'])
    
    return Config(**config_data)
```

## Data Models

### Configuration Schema

**System Configuration (`config/config.json`)**
```json
{
  "MAX_WORKERS": 4,
  "QUEUE_SIZE": 10000,
  "BATCH_SIZE": 50,
  "LOG_PATH": "logs",                    // Relative to app root
  "LOG_FILE_PATTERN": "*.csv",
  "RETRY_ATTEMPTS": 3,
  "RETRY_DELAY": 1.0,
  "PROCESSING_TIMEOUT": 30,
  "YAML_PATH": "config/config.yaml",     // Relative to app root
  "ORDER_BOOK_DB_PATH": "database/order_book.db",  // Relative to app root
  "ENABLE_TRADETRON": false,
  "ENABLE_ALGOTEST": true,
  "ALGOTEST_CONFIG": { ... },
  "TRADETRON_CONFIG": { ... },
  "allowed_weekdays": [0, 1, 2, 3, 4],
  "trading_start_time": "09:15",
  "trading_end_time": "15:30",
  "enable_premarket": true,
  "premarket_start": "09:00",
  "enable_postmarket": true,
  "postmarket_end": "16:00",
  "ZEROMQ_ADDRESS": "tcp://127.0.0.1:5555"
}
```

### Path Resolution Model

All paths in the application follow this resolution pattern:

1. **Configuration Paths**: Stored as relative strings in config files
2. **Runtime Resolution**: Converted to absolute `Path` objects using `PathResolver`
3. **Platform Independence**: `pathlib.Path` handles OS-specific separators
4. **Validation**: Paths validated and created if missing during startup

Example flow:
```
Config: "LOG_PATH": "logs"
  ↓
PathResolver: app_root / "logs"
  ↓
Absolute: /home/user/stoxxo-trading-app/logs (Linux)
          C:\Users\User\stoxxo-trading-app\logs (Windows)
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property Reflection

After analyzing all acceptance criteria, several properties emerged as redundant or overlapping:

- **1.5 and 8.1** both address corrupted virtual environment detection and recreation - these can be combined into a single comprehensive property
- **3.4 and 8.4** both address automatic directory creation - these represent the same behavior
- **5.1 and 10.3** both address first-run default configuration creation - these are the same property
- **6.5 and 10.1** both verify README inclusion in distribution - these are duplicate checks

The consolidated property set eliminates these redundancies while maintaining complete coverage of all testable requirements.

### Correctness Properties

Property 1: Virtual environment auto-creation
*For any* system state where no virtual environment exists, running the launcher should result in a valid virtual environment being created with all dependencies installed
**Validates: Requirements 1.2, 1.3**

Property 2: Dependency installation idempotence
*For any* system with dependencies already installed, running the launcher should skip reinstallation and complete faster than the initial installation
**Validates: Requirements 1.4**

Property 3: Self-healing virtual environment
*For any* corrupted virtual environment state, the launcher should detect the corruption and recreate a valid environment automatically
**Validates: Requirements 1.5, 8.1**

Property 4: Platform-independent path handling
*For any* file path operation in the application code, the system should use `pathlib.Path` objects rather than string concatenation
**Validates: Requirements 2.4**

Property 5: Relative path resolution
*For any* configuration file reference, the resolved path should be relative to the application root directory and work regardless of installation location
**Validates: Requirements 3.1**

Property 6: Database path construction
*For any* database access, the path should be constructed using `Path(__file__).resolve().parent` pattern to ensure portability
**Validates: Requirements 3.2**

Property 7: Strategy path resolution
*For any* strategy YAML loading operation, paths should be resolved relative to the configuration file location
**Validates: Requirements 3.3**

Property 8: Automatic directory creation
*For any* required directory (logs, data, config) that does not exist, the application should create it automatically on startup relative to the application root
**Validates: Requirements 3.4, 8.4**

Property 9: Location independence
*For any* installation location on the filesystem, moving the entire application directory should not break functionality or require configuration changes
**Validates: Requirements 3.5**

Property 10: Streamlit UI launch
*For any* launcher execution, the Streamlit UI should start as the primary process
**Validates: Requirements 4.1**

Property 11: PID file creation
*For any* backend engine start operation, a PID file should be created containing the process ID
**Validates: Requirements 4.3**

Property 12: Graceful backend termination
*For any* Streamlit UI shutdown, if the backend engine is running, it should be gracefully terminated
**Validates: Requirements 4.4**

Property 13: Backend crash recovery
*For any* backend engine crash, the error should be logged and the UI should allow restart without requiring application restart
**Validates: Requirements 4.5**

Property 14: First-run configuration initialization
*For any* first application run where configuration files do not exist, the system should create default configuration files with sensible values
**Validates: Requirements 5.1, 10.3**

Property 15: Database WAL file pairing
*For any* database access, the SQLite WAL file should remain in the same directory as the database file
**Validates: Requirements 5.2**

Property 16: Configuration backup on modification
*For any* configuration file save operation, a backup file should be created before writing the new configuration
**Validates: Requirements 5.3**

Property 17: Database validation on startup
*For any* application startup, the database should be validated for accessibility and integrity before proceeding
**Validates: Requirements 5.4**

Property 18: Immediate configuration persistence
*For any* configuration update operation, changes should be written to disk immediately, not buffered
**Validates: Requirements 5.5**

Property 19: Complete dependency declaration
*For any* Python import in the application code, the corresponding package should be declared in requirements.txt
**Validates: Requirements 6.2**

Property 20: Relative imports within package
*For any* import of an internal module, the import should use relative syntax rather than absolute paths
**Validates: Requirements 6.3**

Property 21: Configuration validation error reporting
*For any* invalid configuration file, the validation error should include the specific field name that failed validation
**Validates: Requirements 7.4**

Property 22: Missing dependency recovery
*For any* missing dependency detected at runtime, the launcher should reinstall all dependencies automatically
**Validates: Requirements 8.2**

Property 23: Stale PID file cleanup
*For any* stale PID file (pointing to non-existent or different process), the application should clean it up and allow a fresh start
**Validates: Requirements 8.3**

Property 24: Transient error retry with backoff
*For any* transient error during launcher operations, the system should retry with exponential backoff
**Validates: Requirements 8.5**

Property 25: Process group isolation
*For any* backend engine start, the process should be created in a new process group isolated from the UI
**Validates: Requirements 9.1**

Property 26: Graceful shutdown signaling
*For any* stop command, the system should send SIGTERM to the backend process to allow graceful shutdown
**Validates: Requirements 9.2**

Property 27: Forced termination on timeout
*For any* process that does not respond to SIGTERM within the timeout period, the system should force termination with SIGKILL
**Validates: Requirements 9.3**

Property 28: Cleanup on exit
*For any* application exit, all temporary files and PID files should be removed
**Validates: Requirements 9.4**

Property 29: Singleton instance enforcement
*For any* attempt to launch a second instance while one is running, the launcher should detect the running instance and prevent the duplicate launch
**Validates: Requirements 9.5**

## Error Handling

### Launcher Script Error Handling

**Python Not Found:**
- Detection: Check exit code of `python --version` or `python3 --version`
- Response: Display clear message "Python is not installed. Please install Python 3.11 or higher."
- Action: Exit with code 1

**Python Version Incompatible:**
- Detection: Parse version from `python --version` output
- Response: Display "Python 3.11+ required. Found: X.Y.Z. Please upgrade Python."
- Action: Exit with code 1

**Virtual Environment Creation Failed:**
- Detection: Check exit code of `python -m venv .venv`
- Response: Display error output and suggest checking disk space and permissions
- Action: Exit with code 1

**Dependency Installation Failed:**
- Detection: Check exit code of `pip install -r requirements.txt`
- Response: Display pip error output and suggest checking internet connection
- Action: Exit with code 1

**Corrupted Virtual Environment:**
- Detection: Check for missing critical files (python executable, pip, site-packages)
- Response: Display "Virtual environment corrupted. Recreating..."
- Action: Remove .venv directory and recreate

### Application Error Handling

**Configuration File Invalid:**
- Detection: JSON/YAML parsing exception or Pydantic validation error
- Response: Display specific field that failed validation with expected format
- Action: Load default configuration and prompt user to fix

**Database Inaccessible:**
- Detection: SQLite connection exception or file permission error
- Response: Log error with full path and permission details
- Action: Prevent application startup, display error in UI

**Backend Engine Crash:**
- Detection: Process exit with non-zero code or unexpected termination
- Response: Log crash details including exit code and stderr output
- Action: Update UI status, enable restart button, preserve crash log

**Port Already in Use:**
- Detection: Streamlit or ZeroMQ bind exception
- Response: Display "Port XXXX already in use. Another instance may be running."
- Action: Suggest checking for running instances or changing port in config

**Missing Required Directory:**
- Detection: Path does not exist when accessed
- Response: Log "Creating missing directory: /path/to/dir"
- Action: Create directory with appropriate permissions

### Error Recovery Strategies

**Exponential Backoff for Transient Errors:**
```python
def retry_with_backoff(func, max_attempts=3, base_delay=1.0):
    for attempt in range(max_attempts):
        try:
            return func()
        except TransientError as e:
            if attempt == max_attempts - 1:
                raise
            delay = base_delay * (2 ** attempt)
            time.sleep(delay)
```

**Automatic Backup Restoration:**
```python
def save_with_backup(file_path, content):
    backup_path = file_path.with_suffix(file_path.suffix + '.backup')
    if file_path.exists():
        shutil.copy(file_path, backup_path)
    try:
        file_path.write_text(content)
    except Exception as e:
        if backup_path.exists():
            shutil.copy(backup_path, file_path)
        raise
```

**Stale PID Cleanup:**
```python
def is_process_running(pid):
    try:
        process = psutil.Process(pid)
        return process.is_running() and "app.py" in " ".join(process.cmdline())
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False

def cleanup_stale_pid(pid_file):
    if pid_file.exists():
        pid = int(pid_file.read_text())
        if not is_process_running(pid):
            pid_file.unlink()
```

## Testing Strategy

### Unit Testing Approach

The testing strategy employs both unit tests for specific scenarios and property-based tests for universal behaviors. Unit tests will cover:

**Path Resolution:**
- Test PathResolver with various relative paths
- Verify correct resolution on different platforms
- Test edge cases like parent directory references

**Configuration Loading:**
- Test loading valid JSON/YAML configurations
- Test handling of missing optional fields
- Test validation error messages for invalid configs

**Environment Validation:**
- Test Python version checking with various versions
- Test virtual environment integrity checking
- Test dependency presence checking

**Process Management:**
- Test PID file creation and cleanup
- Test process termination with SIGTERM/SIGKILL
- Test duplicate instance detection

### Property-Based Testing Approach

Property-based testing will use the **Hypothesis** library for Python to verify universal properties across many randomly generated inputs. The testing framework will be configured to run a minimum of 100 iterations per property test.

**Testing Framework:** Hypothesis (https://hypothesis.readthedocs.io/)

**Configuration:**
```python
from hypothesis import given, settings, strategies as st

@settings(max_examples=100)
@given(st.text())
def test_property(input_data):
    # Property test implementation
    pass
```

**Property Test Examples:**

**Property 1: Virtual environment auto-creation**
```python
# Feature: portable-packaging, Property 1: Virtual environment auto-creation
@settings(max_examples=100)
def test_venv_auto_creation():
    """For any system state without venv, launcher creates valid environment"""
    # Remove .venv if exists
    # Run launcher
    # Verify .venv exists and contains python executable
    # Verify all packages from requirements.txt are installed
```

**Property 4: Platform-independent path handling**
```python
# Feature: portable-packaging, Property 4: Platform-independent path handling
@settings(max_examples=100)
@given(st.lists(st.text(alphabet=st.characters(blacklist_characters='/\\'), min_size=1)))
def test_path_handling_uses_pathlib(path_components):
    """For any file path operation, system uses pathlib.Path"""
    # Construct path using components
    # Verify PathResolver returns Path object
    # Verify no string concatenation with os.sep
```

**Property 9: Location independence**
```python
# Feature: portable-packaging, Property 9: Location independence
@settings(max_examples=100)
@given(st.text(alphabet=st.characters(whitelist_categories=('L', 'N')), min_size=1))
def test_location_independence(new_location):
    """For any installation location, app works after moving"""
    # Copy app to new location
    # Run launcher from new location
    # Verify all paths resolve correctly
    # Verify database and configs are accessible
```

**Property 16: Configuration backup on modification**
```python
# Feature: portable-packaging, Property 16: Configuration backup on modification
@settings(max_examples=100)
@given(st.dictionaries(st.text(), st.integers()))
def test_config_backup_on_save(config_data):
    """For any config save, backup is created first"""
    # Load initial config
    # Modify with config_data
    # Save config
    # Verify backup file exists
    # Verify backup contains previous config
```

**Property 23: Stale PID file cleanup**
```python
# Feature: portable-packaging, Property 23: Stale PID file cleanup
@settings(max_examples=100)
@given(st.integers(min_value=1, max_value=99999))
def test_stale_pid_cleanup(fake_pid):
    """For any stale PID file, app cleans it up"""
    # Create PID file with fake_pid
    # Ensure process with fake_pid doesn't exist or isn't our app
    # Run launcher
    # Verify PID file is cleaned up
    # Verify app starts successfully
```

**Property 29: Singleton instance enforcement**
```python
# Feature: portable-packaging, Property 29: Singleton instance enforcement
@settings(max_examples=100)
def test_singleton_enforcement():
    """For any second launch attempt, system prevents duplicate"""
    # Start first instance
    # Attempt to start second instance
    # Verify second instance detects first and exits
    # Verify only one process is running
```

### Integration Testing

Integration tests will verify end-to-end workflows:

- **Full Launch Sequence:** Run launcher → UI starts → Backend starts → Process orders → Shutdown
- **Configuration Update Flow:** Modify config via UI → Save → Restart backend → Verify new config active
- **Error Recovery Flow:** Corrupt venv → Run launcher → Verify recreation → Verify app works
- **Cross-Platform Compatibility:** Run same package on Windows, macOS, Linux → Verify identical behavior

### Test Organization

```
tests/
├── unit/
│   ├── test_path_resolver.py
│   ├── test_env_validator.py
│   ├── test_config_manager.py
│   └── test_launcher.py
├── property/
│   ├── test_venv_properties.py
│   ├── test_path_properties.py
│   ├── test_config_properties.py
│   └── test_process_properties.py
└── integration/
    ├── test_full_launch.py
    ├── test_config_workflow.py
    └── test_error_recovery.py
```

### Test Execution

```bash
# Run all tests
pytest tests/

# Run only unit tests
pytest tests/unit/

# Run only property tests
pytest tests/property/

# Run with coverage
pytest --cov=app tests/
```

## Implementation Notes

### Migration Strategy

1. **Phase 1: Structure Reorganization**
   - Create new directory structure
   - Move existing files to new locations
   - Update imports to use new paths

2. **Phase 2: Path Resolution Implementation**
   - Implement PathResolver utility
   - Update all hardcoded paths to use PathResolver
   - Test path resolution on all platforms

3. **Phase 3: Launcher Development**
   - Implement Windows launcher script
   - Implement Unix launcher script
   - Implement Python launcher entry point
   - Test launcher on all platforms

4. **Phase 4: Configuration Updates**
   - Update config files to use relative paths
   - Implement default config generation
   - Update ConfigManager to use PathResolver

5. **Phase 5: Testing and Validation**
   - Implement unit tests
   - Implement property-based tests
   - Run integration tests on all platforms
   - Fix any platform-specific issues

6. **Phase 6: Documentation and Packaging**
   - Write comprehensive README
   - Create sample configurations
   - Package distribution
   - Test installation on clean systems

### Platform-Specific Considerations

**Windows:**
- Use `.bat` extension for launcher
- Handle Windows path separators automatically via pathlib
- Use `CREATE_NEW_PROCESS_GROUP` flag for process isolation
- Use `taskkill` for process termination

**macOS/Linux:**
- Use `.sh` extension for launcher
- Set executable permissions with `chmod +x`
- Use `start_new_session=True` for process isolation
- Use `kill` with SIGTERM/SIGKILL for termination

**Cross-Platform:**
- Always use `pathlib.Path` for path operations
- Use `sys.executable` to find Python interpreter
- Use `platform.system()` to detect OS
- Use `psutil` for cross-platform process management

### Performance Considerations

**Startup Time Optimization:**
- Skip dependency installation if already present
- Cache virtual environment validation results
- Lazy-load heavy modules (pandas, numpy)
- Use compiled Python files (.pyc) for faster imports

**Resource Management:**
- Limit log file sizes with rotation
- Clean up old database WAL files periodically
- Use connection pooling for database access
- Implement graceful degradation for non-critical features

### Security Considerations

**File Permissions:**
- Set restrictive permissions on config files (600)
- Set restrictive permissions on database files (600)
- Validate file paths to prevent directory traversal
- Sanitize user input in configuration

**Process Isolation:**
- Run backend in separate process group
- Use virtual environment to isolate dependencies
- Validate PID files to prevent hijacking
- Clean up sensitive data on exit

**Authentication:**
- Store passwords as bcrypt hashes
- Use secure session management in Streamlit
- Implement rate limiting for login attempts
- Log authentication failures for audit

## Deployment

### Distribution Package Creation

```bash
# Create distribution directory
mkdir stoxxo-trading-app-dist

# Copy application files
cp -r app/ stoxxo-trading-app-dist/
cp -r config/ stoxxo-trading-app-dist/
cp requirements.txt stoxxo-trading-app-dist/
cp run_windows.bat stoxxo-trading-app-dist/
cp run_unix.sh stoxxo-trading-app-dist/
cp README.md stoxxo-trading-app-dist/

# Create empty directories
mkdir stoxxo-trading-app-dist/database
mkdir stoxxo-trading-app-dist/logs
mkdir stoxxo-trading-app-dist/data

# Set permissions on Unix launcher
chmod +x stoxxo-trading-app-dist/run_unix.sh

# Create archive
tar -czf stoxxo-trading-app-v1.0.0.tar.gz stoxxo-trading-app-dist/
zip -r stoxxo-trading-app-v1.0.0.zip stoxxo-trading-app-dist/
```

### Installation Instructions (for README)

**Windows:**
1. Extract `stoxxo-trading-app-v1.0.0.zip` to desired location
2. Double-click `run_windows.bat`
3. Wait for dependencies to install (first run only)
4. Streamlit UI will open in your browser

**macOS/Linux:**
1. Extract `stoxxo-trading-app-v1.0.0.tar.gz` to desired location
2. Open terminal in extracted directory
3. Run `./run_unix.sh`
4. Wait for dependencies to install (first run only)
5. Streamlit UI will open in your browser

### System Requirements

- **Python:** 3.11 or higher
- **Operating System:** Windows 10+, macOS 10.15+, Ubuntu 20.04+
- **RAM:** 2GB minimum, 4GB recommended
- **Disk Space:** 500MB for application and dependencies
- **Network:** Internet connection required for first-time dependency installation
- *dependencieson and licatifor app00MB pace:** 5*Disk Sed
- *endB recommminimum, 4G** 2GB - **RAM:u 20.04+
unt15+, Ub macOS 10.indows 10+, W:**temysing Sperat
- **O1 or higher.1ython:** 3 **Pents

-remuiReqtem # Sys##owser

r br open in youUI willeamlit Strnly)
5. rst run oall (fi instncies todepende4. Wait for x.sh`
n `./run_uniry
3. Rudirecto extracted nal inermi2. Open t location
redsir.gz` to de-v1.0.0.taing-apptrad `stoxxo-
1. Extractnux:**
**macOS/Liur browser
 yoill open inlit UI w. Stream
4n only)first rustall (ies to inr dependencit fo Waat`
3.indows.blick `run_w2. Double-cation
 loc` to desired0.0.zipding-app-v1.o-traxxsto `1. Extractndows:**

**Wior README)
ns (fn Instructioatiotall Ins``

###p-dist/
`ding-ap-tra0.zip stoxxog-app-v1.0.-tradin stoxxo -rzip/
dist-app-radingxo-tox st.tar.gzpp-v1.0.0ding-axo-trastoxar -czf rchive
t Create aunix.sh

#t/run_isg-app-dadino-trstoxx
chmod +x erix launchn Unsions o Set permis

#tadag-app-dist/-tradinmkdir stoxxo/logs
distapp-ng-stoxxo-tradidir abase
mkist/datpp-dding-ar stoxxo-traries
mkdicto direCreate empty
# 
dist/rading-app-toxxo-tADME.md sdist/
cp RErading-app-h stoxxo-t run_unix.sp-dist/
cprading-apxo-ttoxws.bat srun_windocp dist/
g-app-radino-t.txt stoxxequirements
cp rdist/ading-app-xxo-trstor config/ -dist/
cp -ading-appo-troxxpp/ stes
cp -r ailpplication f Copy a
#
-app-distingoxxo-tradry
mkdir stion directote distributbash
# Crean

```ioge CreatPackaon ributi Dist##
#t
loymen Depdit

##s for auion failure authenticat Logs
-emptattr login ng fote limitiment raplet
- Im Streamlianagement ine session m Use securt hashes
-yps bcrs are password*
- Stoion:*atticAuthent

** data on exisensitivean up 
- Cleckingt hijaes to prevene PID fil- Validatdencies
e depenatisolnt to ironmel env- Use virtua
ocess grouprate prend in sepaun back:**
- Ration Isolrocess
**Pion
iguratput in confer inSanitize us- 
alversctory trarevent dire to pe file pathsValidat0)
- iles (60 database fs on permissiontiverestricet (600)
- Sonfig files issions on cpermstrictive Set re
- ions:**miss**File Pererations

nsidurity Co Sec
###atures
ical feon-critation for nceful degradment grass
- Impleccee a for databasn poolingioectUse connally
- odicfiles periase WAL databn up old Clearotation
- zes with le siog fiLimit l
- ent:**agemMan*Resource ports

*or faster im) f (.pycfilesn led Pytho- Use compiumpy)
as, n (pandodulesavy m-load he
- Lazyion resultsalidatvironment v enrtualhe vint
- Cac preselreadyn if alationstalncy indeepeSkip d*
- timization:*Opme Ti
**Startup ons
sideratiance Con Performt

###s managemen processs-platformil` for croutUse `pstect OS
-  to detem()`latform.sysUse `preter
-  interpPythone` to find ablcut.exe `sys Useations
-path operr b.Path` fopathlie `usays :**
- Alwatform
**Cross-Plination
rmL for teGTERM/SIGKILill` with SI
- Use `kolationss is for procesion=True`new_sesse `start_
- Ux`th `chmod +ns wiissiotable permcu- Set exe
ern for launch` extensiosh `.senux:**
- ULi**macOS/nation

cess termiill` for pro- Use `taskk
olationis process ` flag forGROUPPROCESS_`CREATE_NEW_e - Us
 pathlibically viaautomatrators ath sepadows pandle Win
- H launcherion for.bat` extens*
- Use `Windows:*ations

**dersi Con-Specifictform Pla

###an systemsclellation on est insta
   - Ttione distribuackags
   - Pationurige confsamplate E
   - CreDMsive REAprehenrite comg**
   - Waginck and PacumentationDose 6: 
6. **Pha issues
ecificm-spany platforFix 
   - rmsll platfon tests on aratio Run integts
   - testy-basedment proper- Imples
    unit test Implementon**
   -nd Validatiting ae 5: Teshas
5. **Per
lvPathResose ger to ufigManaConte - Upda  neration
 config gent default me - Implehs
  e pattiv to use relailesate config f - Updtes**
  Updaiguration Confse 4: 4. **Phalatforms

 all puncher on   - Test lapoint
er entry chn launement Pytho   - Impl script
heraunct Unix l Implemen   -t
ipher scrows launclement Wind- Impment**
   lopcher DeveLaun **Phase 3: 
3.tforms
on all plation ath resolu p  - TestResolver
 Pathe paths to used l hardcode aldaty
   - UputilitResolver  Pathlement  - Imp
 *on*mentatition Imple Path Resolu 2:
2. **Phaseew paths
 to use nportse im- Updatons
   ocatinew lfiles to existing 
   - Move ctureectory struirew date n
   - Cre*ization*eorganructure RPhase 1: St**1. egy

Stration grats

### Mintation Note
## Implemes/
```
estpp t--cov=at esverage
pytRun with coerty/

# opts/pr tesytestts
perty tes only propt/

# Rununitest tests/
pystsnly unit te/

# Run otestsest ts
pytall tes Run ash
#n

```bst Executio
### Tey
```
.pr_recovery── test_errow.py
    └nfig_workflost_co ├── te
   pynch.est_full_lau
    ├── tn/ integratioies.py
└──s_propert_proces   └── test
│perties.pyfig_proon─ test_cs.py
│   ├─tieh_properat─ test_p│   ├─s.py
opertienv_pr─ test_ve ├─  operty/
│.py
├── prlaunchertest_y
│   └── anager.pg_mst_confi ├── tetor.py
│  idaenv_valest_── t
│   ├solver.pyh_reest_pat── t ├│  t/
├── uni
tests/
n

```ioizatt Organr

### Tesical behavioy identrifx → VeacOS, Linudows, m Winckage onRun same pality:** tibimpam Coor-Platf
- **Cross worksify app → Very recreation → Veriflaunchervenv → Run Corrupt *  Flow:*or Recovery- **Erre
ig activnew conffy kend → Veriestart bac Save → R via UI →ify config* Modlow:* Update Fonfiguration**Cdown
-  Shutess orders → Procend starts →tarts → BackI s → Uun launcheruence:** Rl Launch Seq*Ful
- *kflows:
d-to-end worify ensts will veration te
Integrg
ation Testinntegr```

### I running
ess isly one procrify on  # Vets
  exifirst and cts ce deteecond instanerify s Vce
    #cond instanart se stpt toAttemance
    # instStart first  #   "
 icate""s duplm prevent, systech attemptaunany second l"""For     
ement():eton_enforctest_singl
def mples=100)max_exangs(etti@st
enforcemenstance n in9: Singleto 2pertyckaging, Proble-paortature: pon
# Fea`pytht**
``rcemenstance enfoton in Single29:erty op

**Pr```y
uccessfull starts serify app  # V
  leaned uple is c fi Verify PIDncher
    # # Run lau app
   't ourst or isnsn't exi_pid doefaketh ss wiure proce
    # Ensid fake_pwithD file reate PI C"
    #p""s it upp clean aile, stale PID for any   """Fpid):
 up(fake_id_cleanale_pstdef test_e=99999))
lu max_vain_value=1,tegers(mn(st.inive00)
@gxamples=1max_etings(
@setle cleanupID file Prty 23: Stang, Propeable-packagiature: port
# Fe`pythonleanup**
`` clele PID fi23: Staperty **Pro`

``us config
previos inackup conta# Verify bts
    isckup file exerify ba
    # Ve config# Sav
    config_datawith   # Modify   al config
# Load initi""
    "ted first creaup isave, backany config s""For   "):
  config_datakup_on_save(acest_config_b trs()))
def st.integet(),ries(st.textionaiven(st.dic=100)
@gpless(max_examettingon
@scatin modifibackup on tionfigurarty 16: CoPropeackaging, : portable-p Featurehon
#```pytfication**
modip on ion backuurat16: Configperty 
**Pro
```
essibles are accnd configbase arify data # Verrectly
   solve cos refy all path    # Veriocation
w lm neer froRun launch   # n
 locatiopp to new Copy a # ""
    moving"works aftern, app on locatioy installatiFor an""   "tion):
 new_locance(nden_indepeatiotest_loc1))
def ), min_size=N')L', 'ies=('ategoritelist_caracters(whet=st.chlphabn(st.text(aive=100)
@gless(max_exampttingnce
@seindepende: Location  9, Propertyle-packagingture: portabn
# Fea*
```pythopendence* indeocationoperty 9: L
**Prsep
```
h os.ation wit concaten stringfy no   # Verith object
 rns Pa retuolvery PathRes    # Verifomponents
 csingct path u # Constru  ath"""
  pathlib.Psystem usesoperation,  path ny file"""For ants):
    h_componepates_pathlib(ng_usdlist_path_hanf tedeze=1)))
), min_sis='/\\'racterklist_chaacacters(blt.charhabet=sst.text(alp.lists(@given(stes=100)
(max_examplsettingsng
@dlih hanatdependent p-informerty 4: Platg, Propckaginrtable-paFeature: poython
# ing**
```p path handl-independent: Platformperty 4

**Protalled
```xt are ins.tentsrequiremrom s fagey all pack
    # Verifxecutablethon e contains pyists andenv exy .v # Verif
   auncher l   # Runxists
 v if eve .ven   # Remo"
 ""ironment envlid creates valauncher,  venvte withouty system sta"For an""():
    o_creationv_autf test_venles=100)
deampx_exs(mangsetti-creation
@autoenvironment tual rty 1: Vir Propeging,table-packaporature: n
# Fe``pythoon**
`eati auto-crenvironment Virtual ty 1:operPr**

**s:t Exampleroperty Tes
**Pass
```

    ptionplementaerty test im
    # Propdata):put_ty(int_properesef t))
dst.text(
@given(es=100)x_exampl(maettings@sst

rategies as settings, stven, port gi imisrom hypothesthon
f:**
```pyonigurati

**Confio/)eadthedocs.ypothesis.rtps://his (hthes HypotFramework:**
**Testing  test.
er propertyterations p i of 100un a minimumto rured nfigill be cork wramewong f The testits.ted inpueraomly genandcross many rperties aal prouniverso verify  Python t foraryibrhesis** lHypotthe **e l usng wiltid tesbase
Property- Approach
ed Testingoperty-Bas

### Prctionnstance detete i duplica
- TestRM/SIGKILLth SIGTE witions terminat procesup
- Tesd clean aneation crst PID fileTe
- gement:**ess Mana*Procng

*sence checkiendency pret dep Tesecking
-integrity cht menenvirontual 
- Test virrsionsous veth varichecking wi version ythonTest P
- n:**datiot ValiEnvironmens

**nfiginvalid co for essageserror mn alidatio Test vds
-l fielptiona missing ondling oft haions
- TesfiguratON/YAML convalid JSst loading - Te**
g:inadguration LoConfi**ferences

tory re direcparentses like Test edge carms
- latfo different pon ontisolucorrect rerify s
- Vepathelative s rariou vver withhResol- Test Patution:**
Path Resoler:

**ovtests will cUnit haviors. niversal be tests for uasedperty-bios and procenar scificts for speunit tes both  employsstrategy testing oach

Theng Appresti
### Unit Tegy
ing Strat# Test

#
```link()e.un pid_fil        :
   unning(pid)process_rnot is_f )
        i_text()readpid_file.  pid = int():
      ile.exists(d_f   if pi:
 le)d(pid_fipiup_stale_cleanf deFalse

rn         retussDenied):
util.Accerocess, psuchPutil.NoS (psxceptne())
    eess.cmdlioin(proc".j in " py"d "app.unning() anis_rurn process.      ret
  d)l.Process(pisuti= pss oce    pr  :
  ry  td):
  ing(piess_runns_prochon
def i*
```pytID Cleanup:**Stale P
*
 raise
```   _path)
    leath, fiy(backup_p  shutil.cop
          h.exists():backup_pat     if :
   as eception except Exent)
    (contextrite_tath.w   file_p try:
     th)
   backup_paile_path, copy(f    shutil.ts():
    isle_path.exf fikup')
    i+ '.bacfix th.suffix(file_pa.with_suf= file_pathp_path     backuent):
h, contp(file_pat_backuve_with sadefpython
n:**
```storatio Backup Reomatic```

**Aut(delay)
eptime.sle          tempt)
  * at2 *se_delay * (ay = ba  del         e
       rais    
      - 1:x_attempts = mat =mpatteif              e:
entError ast Transi excep
       )return func(              try:
  ts):
    _attempax(mpt in range attem for.0):
   _delay=1sebattempts=3, (func, max_ackoffwith_batry_f re
deonth```py:**
t Errorsr Transienckoff foential Baponies

**Exvery Strategrror Recoons

### E permissitepropriaith apy wate directoron: Cretir"
- Acath/to/ditory: /pissing direcg mCreatin: Log "esponse
- Red when accesst exists noth doetion: Pa
- Detecectory:**Required Dir*Missing config

*ing port in hangstances or cg in for runninckingest cheon: Sugg Actig."
-unnin may be rher instancen use. Anot ialreadyrt XXXX "Posplay onse: Di
- Respionxcept bind eit or ZeroMQamlren: St
- Detectioe:**lready in Us*Port A log

*ashe crreserv button, ptart res enables,statuI te Updaon: U
- Actiput stderr oute andxit coding ecludls in detaiash Log crnse: Responation
-pected termie or unexro codth non-ze exit wiion: Process
- Detectsh:**Crand Engine **Backe in UI

roray er displion startup,plicatPrevent apction: ils
- Aission detaermnd ppath ah full g error witonse: Losp
- Rerorion er permisstion or filen excepionectQLite conDetection: S:**
- ssibleacce In
**Database
user to fixompt on and pratiurnfig default co Load- Action:ted format
xpec eion withlidatailed vald that fc fiecifiplay speise: Dr
- Responsn errotioidaalydantic vion or Pexceptparsing ON/YAML tection: JSid:**
- De File InvalationConfigur

**ingdlHan Error plication
### Ap recreate
tory andvenv direc .moveon: Reti
- Acating..."ed. Recrent corruptl environme"Virtuaay Displponse: esages)
- Rack pip, site-pxecutable, (python eical filesg critk for missinn: Chec
- Detectio*:*nmentEnviroal Virtu*Corrupted  code 1

* withction: Exitction
- Aonne cing internethecksuggest c and rror outputplay pip eDisonse: spt`
- Rements.txuire reqnstall -re of `pip iit cod: Check ex- Detection:**
edailtallation Fncy Ins**Dependeode 1

xit with c E
- Action:rmissionse and pepac ssking diest checkuggutput and sor olay errponse: Dispesvenv`
- Renv .`python -m vcode of xit heck eion: C- Detectiled:**
n FaCreatioonment rtual Envir 1

**Viwith codeon: Exit 
- Actihon."de Pytse upgraPlea. .Y.Znd: XFoud. .11+ requireython 3splay "Pe: Di Responst
-n` outpuversio `python --romn f versioction: ParseDeteble:**
- ncompation Version IPythode 1

**h cn: Exit wit"
- Actio1 or higher.Python 3.1all se insted. Pleatall not ins"Python ise agessay clear monse: Displspn`
- Re --versioon3thion` or `pyon --verse of `pythk exit codhecion: C*
- Detectot Found:*thon Nng

**Pyandlir Hipt ErroScrher 

### Launcdling Hanrror
## E**
ements 9.5quir: Re**Validateslaunch
te uplicarevent the dd pnstance ane running idetect thr should nchee laurunning, ths ile one istance wh a second inpt to launchny* attemment
*For a enforcestanceingleton in9: Sy 2
Propert
ts 9.4**quiremenes: Re
**Validatede removld bes shou fililes and PIDporary fit, all temn exicatioapplFor any*  on exit
*eanupty 28: Clroper

P 9.3**entses: RequiremidatalIGKILL
**Vtion with Snarce termishould fotem  syseriod, theout pn the timeithiM wERond to SIGTespoes not rss that d proceny*For a
*uteoon on timd terminati Forcety 27:

Properents 9.2**quirem: Redates
**Valishutdowngraceful w loess to al procndkeM to the bacnd SIGTERuld sem shothe systeop command, y* stFor ang
*inn signalul shutdowcef Graroperty 26:9.1**

Pnts uiremetes: Req*Validahe UI
*m td frote group isolarocess a new p created inshould bethe process t, tarne sengiy* backend r anion
*Fop isolatrouProcess grty 25: ope8.5**

Prquirements dates: Re
**Valibackoffponential  exthetry wi should rhe systemerations, t launcher opuringt error d* transien
*For anyffackoith bor retry wansient errerty 24: Tr.3**

Propirements 8: Requtes**Valida start
reshallow a ft up and ean iould clation sh, the applict process)feren dif orxistentto non-e(pointing ID file * stale Pup
*For anyclean PID file 3: Staleroperty 2s 8.2**

PRequirementdates: 
**Valiutomaticallyendencies aepall dstall iner should re the launche,at runtimted ndency detecepe* missing dy
*For anyecoverdependency r Missing erty 22:op
Pr*
ents 7.4*remes: Requialidatidation
**Vt failed vald name thaific fielhe specd include t shoulror er validatione, then filratiofigualid con* invng
*For anyortirepon error idatiguration val Confirty 21:

Propents 6.3**Requiremes: alidate
**Vthsabsolute paather than  syntax r relativeld use shoumport, the ilenternal modurt of an ir any* impokage
*Foin pacports withive imty 20: Relatoper

Pr 6.2**rementsdates: RequiValints.txt
**requiremeed in  declarould bee shnding packagpocorresthe e, on codtilica appt in thehon imporny* PytFor aration
*cy declate dependen: Compleperty 19
Pronts 5.5**
equiremelidates: R
**Va bufferedy, notmmediatelen to disk irittshould be wes angration, ch opeon updateatinfigurr any* co
*Foistenceon persatie configurmmediat Ioperty 18:*

Pr4*uirements 5.idates: Reqing
**Valfore proceedbeegrity y and intessibilitcc aated forld be validabase shoutup, the dat starcationpliFor any* app
*n startudation ovaliabase rty 17: Dat*

Propets 5.3*iremens: Requ
**Validategurationnfie new coing th before writ be createdle shouldackup fiation, a be operfile savguration  confiFor any*tion
*on modificaackup guration b Confiroperty 16:2**

Prements 5.equies: Rlidat
**Vaase filetabry as the darectohe same di remain in t file shouldWALhe SQLite ccess, te aatabasr any* d*Foing
 file pairAL: Database W
Property 1510.3**
ments 5.1, Require*Validates: lues
*sible vah senit files wurationconfigte default ould creae system sht, thexisdo not les iguration finfn where co ruplicationny* first apr aon
*Foization initialnfiguratirst-run co Fi14:
Property .5**
uirements 4tes: Req**Validatart
reson plicatiiring apquut reithoestart ww r allouldthe UI shoogged and uld be le error shoh, thine craseng backend 
*For any*ash recoveryckend cr 13: Barty

Prope.4**s 4Requirementlidates: 
**Vainatedy term gracefull beg, it shoulde is runninackend enginthe bwn, if tdoamlit UI shuor any* Stre*Ftion
 termina backend2: Graceful 1

Property3**ments 4. Requiretes:D
**Validass Iprocethe ing d containcreateld be e shou a PID filoperation,ngine start y* backend e*For ane creation
 PID fil11:
Property *
ts 4.1*: Requiremendatesess
**Vali proc primary the start asould UI sh Streamlition, thecher executr any* laun
*Fot UI launchStreamlioperty 10: 
Pr3.5**
uirements  Reqs:idates
**Valon changetiuraquire configity or renctionalnot break fuhould irectory son dapplicati entire theoving tem, me filesysn on thcatioation loy* installFor anence
*nd indepeon Locatioperty 9:8.4**

Pr3.4, quirements dates: Re**Vali
n rootplicatiove to the apatistartup reln cally otitomaau create it shouldcation t, the applioes not exis) that dta, config datory (logs,ired direc requn
*For any*tory creatiodirecmatic y 8: Auto
Propert**
 3.3ementstes: Requiralida
**Vonile locatiration fgufi conve to theelatived rd be resolshoulon, paths g operatiYAML loadinegy  strat
*For any*olution path resgyate Strperty 7:
Pro3.2**
ents equirem Ralidates:ty
**Vrtabilisure pon to enrent` patter.pasolve()_).reile_g `Path(__fcted usinbe construd ul path shoss, these acceatabaor any* d
*Fonstructionath cDatabase py 6: rt

Propeents 3.1**irems: Requ*Validate
*ionation locat installess ofdld work regarctory an diren roottioe applicao the tbe relativ should lved pathe, the resoe referenc filonfigurationor any* colution
*Fth reselative party 5: R

Propeents 2.4**quiremalidates: Reion
**Vatenatncan string cos rather thbject ob.Path`athli`pld use m shoue, the systen codpplicatio aion in theath operat any* file p
*Foringth handlpendent patform-inde 4: Plaoperty
Pr 8.1**
ments 1.5,uirelidates: ReqVay
**automaticallnvironment valid ete a cread re antionhe corrup tdetectd uncher shoule, the laronment statnviual erupted virtor any* corment
*Fl environ virtua-healingy 3: Selfert*

Propnts 1.4*quiremedates: Re
**Valiationtalltial insthe inithan lete faster nd complation aeinstalp ruld skincher shoning the lau, runy installedead alrdependenciestem with any* sysence
*For  idempotnstallationency i 2: DependProperty2, 1.3**

 1.rementsdates: Requi
**Valinstalled iesciendenh all depted wit creaonment beingirtual envalid virn a vesult id runcher shoulg the la runnin exists,ronmentnvitual ere no virwhee ystem stator any* s
*Futo-creationvironment a: Virtual enrty 1Prope

Propertiesectness ## Corrments.

#uireestable reqof all tge te coverapleomg cintaininle maancies whiese redundinates thset elimed property idatThe consolchecks

licate upese are dthribution - ist in dinclusionE EADMfy R veri* bothand 10.1* **6.5 operty
-the same pre ese artion - th creanfigurationdefault cofirst-run s oth addres 10.3** b- **5.1 andavior
same behent the rese repion - thes creatctorytic direma autooth address and 8.4** by
- **3.4ve propertsie comprehenglo a sinintcombined hese can be on - trecreation and ment detectionenvirtual  virss corrupteddre1** both adnd 8.5 a **1.apping:

- or overldanted as redunties emergroper p, severaliteriaptance crg all accezinanaly

After ionflectperty Rero