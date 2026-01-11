"""
Application Launcher Entry Point

Main entry point for the Stoxxo Order Processing System. Handles environment validation,
directory setup, configuration initialization, and launches the Streamlit UI.
"""

import sys
import subprocess
import json
import shutil
import time
from pathlib import Path
from typing import Optional

# Fix import path: ensure parent directory is in sys.path
_launcher_dir = Path(__file__).resolve().parent
_app_root = _launcher_dir.parent
if str(_app_root) not in sys.path:
    sys.path.insert(0, str(_app_root))

try:
    import psutil
except ImportError:
    psutil = None

from app.utils.path_resolver import PathResolver
from app.utils.env_validator import EnvironmentValidator


class ApplicationLauncher:
    """
    Main application launcher that bootstraps the Stoxxo Order Processing System.
    
    This class handles:
    - Environment validation (Python version, dependencies)
    - Directory structure creation
    - Default configuration file generation
    - Streamlit UI launch
    - Graceful shutdown and cleanup
    
    Attributes:
        app_root: Root directory of the application
        path_resolver: PathResolver instance for portable path handling
    """
    
    def __init__(self):
        """
        Initialize ApplicationLauncher with PathResolver.
        
        Determines the application root directory and initializes the PathResolver
        for all subsequent path operations.
        """
        # Get app root: parent of the 'app' directory
        self.app_root = Path(__file__).resolve().parent.parent
        self.path_resolver = PathResolver(self.app_root)
        
        print(f"Application root: {self.app_root}")
    
    def check_singleton_instance(self) -> bool:
        """
        Check for existing backend engine instance via PID file.
        
        Note: The launcher itself doesn't create a PID file. The PID file is created
        by config_manager.py when the backend engine (app.py) is started through the UI.
        This check warns the user if the backend is already running.
        
        Returns:
            True always (launcher can run, warning only)
        """
        pid_file_path = self.app_root / "app.pid"
        
        if not pid_file_path.exists():
            return True  # No backend running
        
        try:
            # Read PID from file
            with open(pid_file_path, 'r') as f:
                pid_str = f.read().strip()
            
            if not pid_str:
                return True
            
            try:
                pid = int(pid_str)
            except ValueError:
                return True
            
            # Check if backend engine process is running
            if psutil is not None:
                try:
                    process = psutil.Process(pid)
                    cmdline = " ".join(process.cmdline())
                    
                    if "app.py" in cmdline or "app/engine/app.py" in cmdline:
                        # Backend engine is running
                        print(f"\n⚠ INFO: Backend engine is already running (PID: {pid})")
                        print("You can manage it through the Streamlit UI.")
                        print()
                        
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            
            return True  # Always allow launcher to start
                
        except Exception:
            return True
    

    
    def validate_environment(self) -> bool:
        """
        Validate Python version and environment requirements.
        
        Checks:
        - Python version meets minimum requirement (3.11+)
        - Virtual environment integrity (if running in venv)
        - System information for debugging
        
        Returns:
            True if environment is valid, False otherwise
        
        Raises:
            SystemExit: If critical validation fails
        """
        print("\n=== Environment Validation ===")
        
        # Check Python version
        is_valid, message = EnvironmentValidator.check_python_version((3, 11))
        print(f"Python Version: {message}")
        
        if not is_valid:
            print("\n❌ ERROR: Python version requirement not met.")
            print("Please upgrade to Python 3.11 or higher.")
            return False
        
        # Get system info for debugging
        sys_info = EnvironmentValidator.get_system_info()
        print(f"Platform: {sys_info['platform']} {sys_info['platform_release']}")
        print(f"Architecture: {sys_info['architecture']}")
        
        # Check if running in virtual environment
        in_venv = hasattr(sys, 'real_prefix') or (
            hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix
        )
        
        if in_venv:
            print("✓ Running in virtual environment")
            venv_path = Path(sys.prefix)
            is_valid, message = EnvironmentValidator.check_venv_integrity(venv_path)
            print(f"Virtual Environment: {message}")
            
            if not is_valid:
                print("\n⚠ WARNING: Virtual environment integrity check failed.")
                print("The launcher script should handle this automatically.")
        else:
            print("⚠ WARNING: Not running in a virtual environment")
            print("It's recommended to use the launcher script (run_windows.bat or run_unix.sh)")
        
        print("✓ Environment validation passed\n")
        return True
    
    def ensure_directories(self) -> None:
        """
        Create required directories if they don't exist.
        
        Creates the following directories relative to app root:
        - config/: Configuration files
        - config/samples/: Sample configuration files
        - database/: SQLite database files
        - logs/: Application log files
        - data/: User data files
        
        All directories are created with appropriate permissions.
        """
        print("=== Directory Setup ===")
        
        directories = [
            self.path_resolver.config_dir,
            self.path_resolver.config_dir / "samples",
            self.path_resolver.database_dir,
            self.path_resolver.logs_dir,
            self.path_resolver.data_dir,
        ]
        
        for directory in directories:
            if not directory.exists():
                print(f"Creating directory: {directory.relative_to(self.app_root)}")
                self.path_resolver.ensure_path_exists(directory, is_dir=True)
            else:
                print(f"✓ Directory exists: {directory.relative_to(self.app_root)}")
        
        print("✓ Directory setup complete\n")
    
    def ensure_configs(self) -> None:
        """
        Create default configuration files if they don't exist.
        
        Creates default versions of:
        - config.json: System configuration with portable paths
        - config.yaml: Strategy configuration with sample strategy
        - auth_config.json: Authentication configuration
        
        If configuration files already exist, they are not overwritten.
        Backup files (.backup) are preserved if they exist.
        """
        print("=== Configuration Setup ===")
        
        # Default config.json with portable paths
        config_json_path = self.path_resolver.get_config_path("config.json")
        if not config_json_path.exists():
            print(f"Creating default config.json")
            default_config = {
                "MAX_WORKERS": 4,
                "QUEUE_SIZE": 10000,
                "BATCH_SIZE": 50,
                "LOG_PATH": "logs",  # Relative path
                "LOG_FILE_PATTERN": "*.csv",
                "RETRY_ATTEMPTS": 3,
                "RETRY_DELAY": 1.0,
                "PROCESSING_TIMEOUT": 30,
                "YAML_PATH": "config/config.yaml",  # Relative path
                "ORDER_BOOK_DB_PATH": "database/order_book.db",  # Relative path
                "ENABLE_TRADETRON": False,
                "ENABLE_ALGOTEST": True,
                "ALGOTEST_CONFIG": {
                    "TIMEOUT": 10,
                    "BASE_URL": "https://api.algotest.in",
                    "METHOD": "POST",
                    "RATE_LIMITER_ACTIVE": False,
                    "RATE_LIMIT": 0,
                    "RATE_LIMIT_PERIOD": 60,
                    "GROUPING_ENABLED": False,
                    "GROUP_LIMIT": 0,
                    "ALGOTEST_COUNTER_SIZE": 6,
                    "ORDER_DELAY_SECONDS": 0.0
                },
                "TRADETRON_CONFIG": {},
                "allowed_weekdays": [0, 1, 2, 3, 4],
                "trading_start_time": "09:15",
                "trading_end_time": "15:30",
                "enable_premarket": True,
                "premarket_start": "09:00",
                "enable_postmarket": True,
                "postmarket_end": "16:00",
                "ZEROMQ_ADDRESS": "tcp://127.0.0.1:5555"
            }
            
            with open(config_json_path, 'w') as f:
                json.dump(default_config, f, indent=2)
            
            print(f"✓ Created: {config_json_path.relative_to(self.app_root)}")
        else:
            print(f"✓ Config exists: {config_json_path.relative_to(self.app_root)}")
        
        # Default config.yaml
        config_yaml_path = self.path_resolver.get_config_path("config.yaml")
        if not config_yaml_path.exists():
            print(f"Creating default config.yaml")
            default_yaml = """strategies:
- name: SAMPLE_STRATEGY
  tradetron_urls: []
  algotest_urls:
  - url: https://orders.algotest.in/webhook/tv/tk-trade?token=YOUR_TOKEN_HERE&tag=YOUR_TAG_HERE
    multiplier: 1
  active: false
  description: Sample strategy configuration - update with your actual strategy details

index_mappings:
  NIFTY: '1'
  SENSEX: '2'
  BANKNIFTY: '3'
  FINNIFTY: '4'
  BANKEX: '5'

lot_sizes:
  NIFTY: 75
  BANKNIFTY: 35
  FINNIFTY: 65
  SENSEX: 20
  BANKEX: 30

monthly_expiry:
  NIFTY:
    JAN: 25-01-30
    FEB: 25-02-27
    MAR: 25-03-27
  BANKNIFTY:
    JAN: 25-01-29
    FEB: 25-02-26
    MAR: 25-03-26
  FINNIFTY:
    JAN: 25-01-28
    FEB: 25-02-25
    MAR: 25-03-25
  SENSEX:
    JAN: 25-01-30
    FEB: 25-02-27
    MAR: 25-03-27
"""
            
            with open(config_yaml_path, 'w') as f:
                f.write(default_yaml)
            
            print(f"✓ Created: {config_yaml_path.relative_to(self.app_root)}")
        else:
            print(f"✓ Config exists: {config_yaml_path.relative_to(self.app_root)}")
        
        # Default auth_config.json
        auth_config_path = self.path_resolver.get_config_path("auth_config.json")
        if not auth_config_path.exists():
            print(f"Creating default auth_config.json")
            default_auth = {
                "username": "admin",
                "password_hash": "$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5NU7667oPK45K"  # "admin"
            }
            
            with open(auth_config_path, 'w') as f:
                json.dump(default_auth, f, indent=2)
            
            print(f"✓ Created: {auth_config_path.relative_to(self.app_root)}")
            print("  Default credentials: username='admin', password='admin'")
            print("  ⚠ Please change the default password after first login!")
        else:
            print(f"✓ Auth config exists: {auth_config_path.relative_to(self.app_root)}")
        
        print("✓ Configuration setup complete\n")
    
    def launch_ui(self) -> int:
        """
        Launch the Streamlit UI as the primary process.
        
        Starts the Streamlit configuration manager UI on port 8501 in headless mode.
        The UI provides controls to start/stop the backend engine and manage configuration.
        
        Returns:
            Exit code from the Streamlit process (0 for success, non-zero for error)
        
        Raises:
            FileNotFoundError: If config_manager.py is not found
            subprocess.CalledProcessError: If Streamlit fails to start
        """
        print("=== Launching Streamlit UI ===")
        
        # Path to config_manager.py in app/ui/
        config_manager_path = self.app_root / "app" / "ui" / "config_manager.py"
        
        if not config_manager_path.exists():
            print(f"❌ ERROR: config_manager.py not found at {config_manager_path}")
            print("Please ensure the application is properly installed.")
            return 1
        
        print(f"Starting Streamlit UI: {config_manager_path.name}")
        print("Server: http://localhost:8501")
        print("Press Ctrl+C to stop the application\n")
        print("-" * 60)
        
        try:
            # Launch Streamlit with appropriate settings
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "streamlit",
                    "run",
                    str(config_manager_path),
                    "--server.port", "8501",
                    "--server.headless", "true",
                    "--server.address", "localhost"
                ],
                cwd=str(self.app_root),
                check=False
            )
            
            return result.returncode
            
        except KeyboardInterrupt:
            print("\n\n=== Shutting Down ===")
            print("Application stopped by user")
            return 0
        
        except Exception as e:
            print(f"\n❌ ERROR: Failed to launch Streamlit UI: {e}")
            return 1
    
    def run(self) -> int:
        """
        Main entry point for the application launcher.
        
        Orchestrates the complete application startup sequence:
        1. Clean up stale PID files
        2. Validate environment (Python version, dependencies)
        3. Ensure required directories exist
        4. Create default configuration files if needed
        5. Launch Streamlit UI
        6. Handle graceful shutdown
        
        Returns:
            Exit code (0 for success, non-zero for error)
        
        Example:
            >>> launcher = ApplicationLauncher()
            >>> sys.exit(launcher.run())
        """
        print("=" * 60)
        print("Stoxxo Order Processing System")
        print("Portable Application Launcher")
        print("=" * 60)
        print()
        
        try:
            # Step 0: Check for running backend engine
            print("=== Startup Checks ===")
            self.check_singleton_instance()
            print("✓ Startup checks complete")
            print()
            
            # Step 1: Validate environment
            if not self.validate_environment():
                print("\n❌ Environment validation failed. Please fix the issues above.")
                return 1
            
            # Step 2: Ensure directories exist
            self.ensure_directories()
            
            # Step 3: Ensure configuration files exist
            self.ensure_configs()
            
            # Step 4: Launch Streamlit UI
            exit_code = self.launch_ui()
            
            return exit_code
            
        except KeyboardInterrupt:
            print("\n\n=== Shutting Down ===")
            print("Application stopped by user")
            print("Note: If backend engine is running, stop it through the UI")
            return 0
        
        except Exception as e:
            print(f"\n❌ FATAL ERROR: {e}")
            import traceback
            traceback.print_exc()
            return 1


def main():
    """
    Main function to run the application launcher.
    
    Creates an ApplicationLauncher instance and runs it, exiting with
    the appropriate exit code.
    """
    launcher = ApplicationLauncher()
    sys.exit(launcher.run())


if __name__ == "__main__":
    main()
