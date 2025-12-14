import streamlit as st
import json
import yaml
import subprocess
import psutil
import os
import signal
from pathlib import Path
from typing import Dict, Any, List, Optional
import time
import asyncio
import sys
from datetime import datetime
import bcrypt
import copy
import pandas as pd
import atexit
from loguru import logger
import threading
from concurrent.futures import ThreadPoolExecutor

# Fix imports to work when run as Streamlit script
_current_file = Path(__file__).resolve()
_app_root = _current_file.parent.parent.parent
if str(_app_root) not in sys.path:
    sys.path.insert(0, str(_app_root))

# Configure logging for UI
logger.remove()  # Remove default handler
logger.add(
    sys.stderr,
    format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
    level="INFO",
    colorize=True
)
# Also log to file for debugging
ui_log_path = _app_root / "logs" / "ui_debug.log"
ui_log_path.parent.mkdir(parents=True, exist_ok=True)
logger.add(
    str(ui_log_path),
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
    level="INFO",
    rotation="10 MB",
    retention="3 days"
)

from app.ui.zeromq_sender import ZeroMQSender
from app.ui.order_book_client import OrderBookClient
from app.ui.position_parser import parse_stoxxo_csv, calculate_differences
from app.utils.path_resolver import PathResolver

# Add timeout decorator for operations that might hang
import functools
import signal

def timeout_handler(signum, frame):
    raise TimeoutError("Operation timed out")

def with_timeout(timeout_seconds=30):
    """Decorator to add timeout to functions"""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Set up timeout signal (Unix only)
            if hasattr(signal, 'SIGALRM'):
                old_handler = signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(timeout_seconds)
            
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                # Clean up timeout signal (Unix only)
                if hasattr(signal, 'SIGALRM'):
                    signal.alarm(0)
                    signal.signal(signal.SIGALRM, old_handler)
        return wrapper
    return decorator

class ConfigManager:
    """Manages configuration files and application lifecycle"""
    
    def __init__(self, path_resolver: PathResolver):
        """
        Initialize ConfigManager with PathResolver for portable path handling.
        
        Registers cleanup handler to ensure graceful shutdown on exit (Requirements 9.4).
        
        Args:
            path_resolver: PathResolver instance for resolving application paths
        """
        self.path_resolver = path_resolver
        self.config_json_path = str(path_resolver.get_config_path("config.json"))
        self.config_yaml_path = str(path_resolver.get_config_path("config.yaml"))
        self.pid_file_path = path_resolver.app_root / "app.pid"
        self.auth_json_path = path_resolver.get_config_path("auth_config.json")
        
        # Register cleanup handler for graceful shutdown on exit (Requirements 9.4)
        atexit.register(self._cleanup_on_exit)
        
    def load_json_config(self) -> Dict[str, Any]:
        """Load JSON configuration with error handling"""
        try:
            if not Path(self.config_json_path).exists():
                st.error(f"Config file not found: {self.config_json_path}")
                return self._get_default_json_config()
            
            with open(self.config_json_path, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            st.error(f"Invalid JSON format: {e}")
            return self._get_default_json_config()
        except Exception as e:
            st.error(f"Error loading JSON config: {e}")
            return self._get_default_json_config()
        
    # --- NEW METHOD: Load Hashed Credentials ---
    def load_auth_config(self) -> Dict[str, str]:
        """
        Load authentication credentials (username: hashed_password).
        Default credentials: username='admin', password='admin'
        """
        try:
            # Default hash for 'admin' password (bcrypt hash of 'admin')
            # This is the default password that will be set on first run
            default_hash = "$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5NU7667oPK45K"
            default_config = {"admin": default_hash}
            
            if not Path(self.auth_json_path).exists():
                # Create default config file with admin/admin credentials
                self.save_auth_config(default_config)
                logger.info("Created default auth config with admin/admin credentials")
                return default_config
            
            with open(self.auth_json_path, 'r') as f:
                config = json.load(f)
                
                # Handle old format: {"username": "admin", "password_hash": "..."}
                # Convert to new format: {"admin": "..."}
                if "username" in config and "password_hash" in config:
                    username = config["username"]
                    password_hash = config["password_hash"]
                    new_config = {username: password_hash}
                    # Save in new format
                    self.save_auth_config(new_config)
                    logger.info(f"Converted auth config from old format to new format for user: {username}")
                    return new_config
                
                return config
        except Exception as e:
            st.error(f"Error loading Auth config: {e}")
            logger.error(f"Error loading auth config: {e}")
            # Return default config on error
            return {"admin": "$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5NU7667oPK45K"}

    # --- NEW METHOD: Save Hashed Credentials ---
    def save_auth_config(self, auth_config: Dict[str, str]) -> bool:
        """Save authentication credentials"""
        try:
            with open(self.auth_json_path, 'w') as f:
                json.dump(auth_config, f, indent=2)
            return True
        except Exception as e:
            st.error(f"Error saving Auth config: {e}")
            return False
    
    def load_yaml_config(self) -> Dict[str, Any]:
        """Load YAML configuration with error handling"""
        try:
            if not Path(self.config_yaml_path).exists():
                st.error(f"Config file not found: {self.config_yaml_path}")
                return self._get_default_yaml_config()
            
            with open(self.config_yaml_path, 'r') as f:
                return yaml.safe_load(f) or {}
        except yaml.YAMLError as e:
            st.error(f"Invalid YAML format: {e}")
            return self._get_default_yaml_config()
        except Exception as e:
            st.error(f"Error loading YAML config: {e}")
            return self._get_default_yaml_config()
    
    def save_json_config(self, config: Dict[str, Any]) -> bool:
        """Save JSON configuration with validation and backup"""
        try:
            backup_path = Path(f"{self.config_json_path}.backup")
            config_path = Path(self.config_json_path)

            # Create backup by replacing any existing backup file
            if config_path.exists():
                config_path.replace(backup_path)

            # Validate before saving
            if not self._validate_json_config(config):
                # If validation fails, restore the backup
                if backup_path.exists():
                    backup_path.replace(config_path)
                return False

            with open(self.config_json_path, 'w') as f:
                json.dump(config, f, indent=2)

            return True
        except Exception as e:
            st.error(f"Error saving JSON config: {e}")
            # Restore backup if it exists
            backup_path = Path(f"{self.config_json_path}.backup")
            config_path = Path(self.config_json_path)
            if backup_path.exists():
                backup_path.replace(config_path)
            return False
    
    def save_yaml_config(self, config: Dict[str, Any]) -> bool:
        """Save YAML configuration with validation and backup"""
        try:
            backup_path = Path(f"{self.config_yaml_path}.backup")
            config_path = Path(self.config_yaml_path)
            
            # Create backup by replacing any existing backup file
            if config_path.exists():
                config_path.replace(backup_path)

            # Validate before saving
            if not self._validate_yaml_config(config):
                # If validation fails, restore the backup
                if backup_path.exists():
                    backup_path.replace(config_path)
                return False

            with open(self.config_yaml_path, 'w') as f:
                yaml.dump(config, f, default_flow_style=False, indent=2, sort_keys=False)

            return True
        except Exception as e:
            st.error(f"Error saving YAML config: {e}")
            # Restore backup if it exists
            backup_path = Path(f"{self.config_yaml_path}.backup")
            config_path = Path(self.config_yaml_path)
            if backup_path.exists():
                backup_path.replace(config_path)
            return False
    
    def _validate_json_config(self, config: Dict[str, Any]) -> bool:
        """Validate JSON configuration structure"""
        required_fields = ['MAX_WORKERS', 'QUEUE_SIZE', 'BATCH_SIZE', 'LOG_PATH']
        for field in required_fields:
            if field not in config:
                st.error(f"Missing required field: {field}")
                return False
        return True
    
    def _validate_yaml_config(self, config: Dict[str, Any]) -> bool:
        """Validate YAML configuration structure"""
        if 'strategies' not in config or not isinstance(config['strategies'], list):
            st.error("Invalid strategies configuration")
            return False
        return True
    
    def _get_default_json_config(self) -> Dict[str, Any]:
        """Return default JSON configuration"""
        return {
            "MAX_WORKERS": 4,
            "QUEUE_SIZE": 10000,
            "BATCH_SIZE": 50,
            "LOG_PATH": "",
            "LOG_FILE_PATTERN": "*.csv",
            "RETRY_ATTEMPTS": 3,
            "RETRY_DELAY": 1.0,
            "PROCESSING_TIMEOUT": 30,
            "YAML_PATH": "",
            "ENABLE_TRADETRON": True,
            "ENABLE_ALGOTEST": False,
            "ALGOTEST_CONFIG": {},
            "TRADETRON_CONFIG": {},
            "allowed_weekdays": [0, 1, 2, 3, 4],
            "trading_start_time": "09:15",
            "trading_end_time": "15:30"
        }
    
    def _get_default_yaml_config(self) -> Dict[str, Any]:
        """Return default YAML configuration"""
        return {
            "strategies": [],
            "index_mappings": {},
            "lot_sizes": {},
            "monthly_expiry": {}
        }
    
    # --- NEW HELPER METHOD ---
    def _get_all_pids_from_file(self) -> List[int]:
        """
        Reads all PIDs from the PID file (one per line).
        Returns empty list if file doesn't exist or is invalid.
        """
        pids = []
        try:
            if self.pid_file_path.exists():
                with self.pid_file_path.open('r') as f:
                    for line in f:
                        line = line.strip()
                        if line and line.isdigit():
                            pids.append(int(line))
        except (IOError, ValueError):
            pass
        return pids
    
    def _get_pid_from_file(self) -> Optional[int]:
        """
        Reads the current (last) PID from the PID file.
        Returns None if not found or invalid.
        """
        pids = self._get_all_pids_from_file()
        return pids[-1] if pids else None
    
    def _write_pid_to_file(self, pid: int):
        """
        Writes a new PID to the PID file.
        Creates the file if it doesn't exist.
        """
        try:
            with self.pid_file_path.open('a') as f:
                f.write(f"{pid}\n")
        except IOError as e:
            logger.error(f"Failed to write PID to file: {e}")
    
    def _remove_pid_from_file(self, pid: int):
        """
        Removes a specific PID from the PID file.
        Keeps the file but removes only the specified PID line.
        """
        try:
            if not self.pid_file_path.exists():
                return
            
            # Read all PIDs
            pids = self._get_all_pids_from_file()
            
            # Remove the specified PID
            pids = [p for p in pids if p != pid]
            
            # Rewrite the file with remaining PIDs
            with self.pid_file_path.open('w') as f:
                for p in pids:
                    f.write(f"{p}\n")
                    
        except IOError as e:
            logger.error(f"Failed to remove PID from file: {e}")
    
    def _kill_zombie_processes(self) -> List[int]:
        """
        Checks all PIDs in the file and kills any zombie/orphaned processes.
        Returns list of PIDs that were killed.
        """
        killed_pids = []
        all_pids = self._get_all_pids_from_file()
        
        for pid in all_pids:
            try:
                process = psutil.Process(pid)
                cmdline = " ".join(process.cmdline())
                
                # Check if it's our app process
                if "app.py" in cmdline or "app/engine/app.py" in cmdline:
                    logger.warning(f"Found zombie process (PID: {pid}). Killing it...")
                    
                    # Kill the process
                    if os.name == 'nt':
                        subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], 
                                     capture_output=True, timeout=5)
                    else:
                        try:
                            os.killpg(os.getpgid(pid), signal.SIGKILL)
                        except ProcessLookupError:
                            process.kill()
                    
                    killed_pids.append(pid)
                    self._remove_pid_from_file(pid)
                else:
                    # Not our process, remove from file
                    self._remove_pid_from_file(pid)
                    
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                # Process doesn't exist, remove from file
                self._remove_pid_from_file(pid)
            except Exception as e:
                logger.error(f"Error checking PID {pid}: {e}")
        
        return killed_pids
    
    def _cleanup_on_exit(self):
        """
        Cleanup handler called on application exit (Requirements 9.4).
        
        Ensures:
        - Backend process is stopped if running
        - PID is removed from file (file is kept for tracking)
        - Temporary files are cleaned up
        """
        try:
            # Check if backend is running and stop it
            pid = self._get_pid_from_file()
            if pid:
                try:
                    process = psutil.Process(pid)
                    if process.is_running():
                        # Try graceful shutdown first
                        if os.name == 'nt':
                            subprocess.run(['taskkill', '/T', '/PID', str(pid)], 
                                         capture_output=True, timeout=5)
                        else:
                            try:
                                os.killpg(os.getpgid(pid), signal.SIGTERM)
                            except ProcessLookupError:
                                process.terminate()
                        
                        # Wait briefly for graceful shutdown
                        try:
                            process.wait(timeout=3)
                        except psutil.TimeoutExpired:
                            # Force kill if still running
                            if os.name == 'nt':
                                subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], 
                                             capture_output=True, timeout=2)
                            else:
                                try:
                                    os.killpg(os.getpgid(pid), signal.SIGKILL)
                                except ProcessLookupError:
                                    process.kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied, subprocess.TimeoutExpired):
                    pass  # Process already gone or inaccessible
            
            # Remove PID from file (keep file for tracking history)
            if pid:
                self._remove_pid_from_file(pid)
            
            # Clear session state
            if hasattr(st, 'session_state'):
                st.session_state.app_pid = None
                st.session_state.app_start_time = None
            
        except Exception:
            # Silently ignore errors during cleanup to avoid breaking exit
            pass

    def is_app_running(self) -> bool:
        """
        Checks if the application is running by reading the PID file and verifying the process.
        This is the new "source of truth".
        """
        pid = self._get_pid_from_file()
        if not pid:
            return False
        
        try:
            process = psutil.Process(pid)
            # Extra check: Make sure the running process is actually our script.
            # This prevents a stale PID from matching a new, unrelated process.
            cmdline = " ".join(process.cmdline())
            if "app.py" in cmdline or "app/engine/app.py" in cmdline:
                st.session_state.app_pid = pid  # Keep session_state in sync for the UI
                return process.is_running()
            else:
                # The PID exists, but it's not our app. Remove stale PID.
                self._remove_pid_from_file(pid)
                return False
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            # The process with that PID is gone. Remove stale PID.
            self._remove_pid_from_file(pid)
            return False

    # --- MODIFIED: Writes the PID to the file on successful start ---
    def start_application(self, json_config_path: str) -> bool:
        """
        Starts the main application with process isolation and tracks it via PID file.
        
        Implements zombie process cleanup:
        - Checks PID file for existing PIDs
        - Kills any zombie/orphaned processes
        - Removes killed PIDs from file
        - Adds new PID to file
        
        Singleton instance enforcement (Requirements 9.5):
        - Checks for existing running instance
        - Prevents duplicate launches
        
        Process isolation (Requirements 9.1):
        - Windows: Uses CREATE_NEW_PROCESS_GROUP to isolate from UI process
        - Unix: Uses start_new_session=True to create new process group
        
        Args:
            json_config_path: Path to the JSON configuration file
            
        Returns:
            True if application started successfully, False otherwise
        """
        try:
            # Step 1: Kill any zombie processes and clean up stale PIDs
            killed_pids = self._kill_zombie_processes()
            if killed_pids:
                st.info(f"🧹 Cleaned up {len(killed_pids)} zombie process(es): {killed_pids}")
            
            # Step 2: Singleton enforcement - check if instance is already running
            if self.is_app_running():
                st.warning("⚠️ Application is already running! Cannot start duplicate instance.")
                return False

            # Use PathResolver to get portable paths
            app_script_path = self.path_resolver.app_root / "app" / "engine" / "app.py"
            
            # Resolve config path - if it's relative, resolve it relative to app_root
            if Path(json_config_path).is_absolute():
                abs_json_config_path = Path(json_config_path)
            else:
                abs_json_config_path = self.path_resolver.get_config_path(json_config_path)

            if not app_script_path.exists():
                st.error(f"FATAL: Application script not found at: {app_script_path}")
                return False
            
            cmd = [sys.executable, str(app_script_path), str(abs_json_config_path)]

            # Handle process creation for different OS with process isolation
            # Requirements 9.1: Create new process group to isolate from UI
            popen_kwargs = {'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE, 'text': True}
            if os.name == 'nt':
                # Windows: CREATE_NEW_PROCESS_GROUP isolates the backend process
                popen_kwargs['creationflags'] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                # Unix: start_new_session creates a new session and process group
                popen_kwargs['start_new_session'] = True

            process = subprocess.Popen(cmd, **popen_kwargs)
            
            time.sleep(2)  # Give the app a moment to start or fail

            if process.poll() is not None:
                stdout, stderr = process.communicate()
                st.error("Application failed to start. See error from subprocess below:")
                st.code(f"STDERR:\n{stderr}\n\nSTDOUT:\n{stdout}", language='bash')
                return False

            # Step 3: Write new PID to file (append mode to preserve history)
            # Requirements 4.3: Write process ID to PID file for tracking
            self._write_pid_to_file(process.pid)

            st.session_state.app_pid = process.pid
            st.session_state.app_start_time = datetime.now()
            st.success(f"✅ Application started successfully (PID: {process.pid})")
            return True
            
        except Exception as e:
            st.error(f"An exception occurred while trying to start the application: {e}")
            return False
    
    # --- MODIFIED: Reads the PID from the file and deletes it on successful stop ---
    def stop_application(self, timeout: int = 10) -> bool:
        """
        Stops the main application using graceful shutdown with timeout and forced termination.
        
        Shutdown sequence:
        1. Send SIGTERM for graceful shutdown (Requirements 9.2)
        2. Wait up to timeout seconds for process to exit
        3. If timeout exceeded, send SIGKILL for forced termination (Requirements 9.3)
        4. Clean up PID file and temporary files (Requirements 9.4)
        
        Args:
            timeout: Maximum seconds to wait for graceful shutdown before forcing
            
        Returns:
            True if application stopped successfully, False otherwise
        """
        pid = self._get_pid_from_file()

        if not pid or not self.is_app_running():
            st.warning("Application is not running or PID not found!")
            return False
        
        try:
            process = psutil.Process(pid)
            
            # Step 1: Send SIGTERM for graceful shutdown (Requirements 9.2)
            if os.name == 'nt':
                # Windows: Use taskkill without /F flag for graceful termination
                subprocess.run(['taskkill', '/T', '/PID', str(pid)], capture_output=True)
            else:
                # Unix: Send SIGTERM to process group for graceful shutdown
                try:
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
                except ProcessLookupError:
                    # Process might not be a group leader, try direct signal
                    process.terminate()
            
            # Step 2: Wait for process to exit gracefully
            try:
                process.wait(timeout=timeout)
                st.success(f"Process terminated gracefully (PID: {pid})")
            except psutil.TimeoutExpired:
                # Step 3: Timeout exceeded, force termination (Requirements 9.3)
                st.warning(f"Process did not stop within {timeout}s. Forcing termination...")
                
                if os.name == 'nt':
                    # Windows: Use taskkill with /F flag for forced termination
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True)
                else:
                    # Unix: Send SIGKILL to process group for forced termination
                    try:
                        os.killpg(os.getpgid(pid), signal.SIGKILL)
                    except ProcessLookupError:
                        # Process might not be a group leader, try direct signal
                        process.kill()
                
                # Wait a bit more for forced termination
                try:
                    process.wait(timeout=2)
                    st.success(f"Process forcefully terminated (PID: {pid})")
                except psutil.TimeoutExpired:
                    st.error("Failed to terminate process even with SIGKILL")
                    return False
            
            # Step 4: Remove PID from file (Requirements 9.4)
            self._remove_pid_from_file(pid)
            
            # Clear session state
            st.session_state.app_pid = None
            st.session_state.app_start_time = None
            
            st.success(f"✅ Process terminated and PID removed from tracking (PID: {pid})")
            return True
                
        except (ProcessLookupError, psutil.NoSuchProcess):
            st.warning("Process was already gone. Removing PID from file.")
            self._remove_pid_from_file(pid)
            st.session_state.app_pid = None
            st.session_state.app_start_time = None
            return True
        except Exception as e:
            st.error(f"Error stopping application: {e}")
            # Try to remove PID even on error
            if pid:
                self._remove_pid_from_file(pid)
            return False

def render_user_management(config_manager: ConfigManager):
    """Render the user management tab for password change."""
    st.header("🔑 Account Management")
    st.info("Change your password. Must be at least 8 characters.")
    
    auth_config = config_manager.load_auth_config()
    current_user = st.session_state.username
    
    st.write(f"Editing password for user: **{current_user}**")
    
    with st.form("password_change_form"):
        old_password = st.text_input("Current Password", type="password")
        new_password = st.text_input("New Password", type="password")
        confirm_password = st.text_input("Confirm New Password", type="password")
            
        submitted = st.form_submit_button("Change Password", type="primary")

    if submitted:
        # 1. Check if user exists
        if current_user not in auth_config:
            st.error("❌ User not found in authentication config.")
        # 2. Check current password
        elif not check_credentials_hash(current_user, old_password, auth_config):
            st.error("❌ Current password is incorrect.")
        # 3. Check new password validity
        elif len(new_password) < 8:
            st.error("❌ New password must be at least 8 characters long.")
        # 4. Check new password confirmation
        elif new_password != confirm_password:
            st.error("❌ New password and confirmation do not match.")
        else:
            # 5. Hash and save new password
            hashed_new_password = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            
            # Update the config in memory
            new_auth_config = auth_config.copy()
            new_auth_config[current_user] = hashed_new_password
            
            if config_manager.save_auth_config(new_auth_config):
                st.success("✅ Password changed successfully! Please login with your new password on next session.")
                st.toast("Password updated!", icon="🔒")
                time.sleep(1)
                st.rerun()
            else:
                st.error("❌ An error occurred while saving the new password.")
                    


# --- NEW AUTHENTICATION LOGIC (Place after ConfigManager class) ---

def check_credentials_hash(username, password, auth_config):
    """Checks the provided password against the hashed password using bcrypt."""
    if username not in auth_config:
        return False
    
    # Check if the entered password matches the stored hash
    # .encode('utf-8') is necessary for bcrypt
    try:
        hashed_password = auth_config[username].encode('utf-8')
        return bcrypt.checkpw(password.encode('utf-8'), hashed_password)
    except Exception:
        # Handle case where hash is corrupted or not a valid bcrypt hash
        return False

def login_form(config_manager: ConfigManager):
    """Renders the login form and handles submission."""
    
    # Clear any existing elements to prevent conflicts
    st.empty()
    
    st.markdown("""
        <style>
        /* CSS to center the login box for a cleaner look */
        .login-container {
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            width: 350px;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 4px 8px rgba(0,0,0,0.1);
            background-color: #f0f2f6;
        }
        </style>
        <div class="login-container">
            <h1 style='text-align: center; color: #1f77b4;'>Stoxxo Order Processor</h1>
        </div>
    """, unsafe_allow_html=True)

    try:
        auth_config = config_manager.load_auth_config()
    except Exception as e:
        st.error(f"❌ Error loading authentication config: {e}")
        return

    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown("<div style='margin-top: 100px;'></div>", unsafe_allow_html=True)
        with st.form("login_form", clear_on_submit=True):
            st.subheader("Enter Credentials")
            username = st.text_input("Username", key="login_username", placeholder="admin")
            password = st.text_input("Password", type="password", key="login_password", placeholder="admin")
            submitted = st.form_submit_button("Log In", type="primary", use_container_width=True)

            if submitted:
                if not username or not password:
                    st.error("❌ Please enter both username and password")
                elif check_credentials_hash(username, password, auth_config):
                    st.session_state['logged_in'] = True
                    st.session_state['username'] = username
                    st.success(f"✅ Welcome, {username}!")
                    time.sleep(1)  # Brief pause to show success message
                    st.rerun()
                else:
                    st.error("❌ Incorrect Username or Password")
                    
        # Show default credentials hint
        st.info("💡 Default credentials: admin / admin")

# Session State Initialization - Initialize all required states early
if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False
if 'username' not in st.session_state:
    st.session_state['username'] = None
if 'app_initialized' not in st.session_state:
    st.session_state['app_initialized'] = False

# Async helper function to run async operations in a separate thread
def run_async_in_thread(coro):
    """Run async coroutine in a separate thread to avoid event loop conflicts"""
    def run_in_thread():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()
    
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(run_in_thread)
        return future.result(timeout=30)  # 30 second timeout

def main():
    """Main application entry point"""
    
    # Set page config first, before any other Streamlit calls
    st.set_page_config(
        page_title="Stoxxo Order Processor",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # Initialize session state
    if 'config_manager' not in st.session_state:
        try:
            # Initialize PathResolver with app root (two levels up from this file)
            app_root = Path(__file__).resolve().parent.parent.parent
            path_resolver = PathResolver(app_root)
            st.session_state.config_manager = ConfigManager(path_resolver)
            st.session_state.app_initialized = True
        except Exception as e:
            st.error(f"❌ Failed to initialize application: {e}")
            st.stop()
    
    if 'app_pid' not in st.session_state:
        st.session_state.app_pid = None
    
    if 'app_start_time' not in st.session_state:
        st.session_state.app_start_time = None
    
    config_manager = st.session_state.config_manager
    
    # CHECK LOGIN STATUS
    if not st.session_state.logged_in:
        login_form(config_manager) # Show login form
        return # STOP execution of the rest of the app
    
    
    # Custom CSS
    st.markdown("""
        <style>
        .main-header {
            font-size: 2.5rem;
            font-weight: bold;
            color: #1f77b4;
            text-align: center;
            padding: 1rem 0;
        }
        .status-running {
            color: #28a745;
            font-weight: bold;
        }
        .status-stopped {
            color: #dc3545;
            font-weight: bold;
        }
        .stButton button {
            width: 100%;
        }
        div[data-testid="stExpander"] div[role="button"] p {
            font-size: 1.1rem;
            font-weight: 600;
        }
        </style>
    """, unsafe_allow_html=True)
    
    
    st.markdown('<div class="main-header">📊 Stoxxo Order Processor</div>', unsafe_allow_html=True)
    st.markdown("### Configuration Management System")
    
    # Sidebar - Application Control
    with st.sidebar:
        st.header("🎛️ Application Control")
        
        is_running = config_manager.is_app_running()
        
        if is_running:
            st.markdown('<p class="status-running">🟢 Application Running</p>', unsafe_allow_html=True)
            if st.session_state.app_start_time:
                uptime = datetime.now() - st.session_state.app_start_time
                st.info(f"⏱️ Uptime: {str(uptime).split('.')[0]}")
            st.info(f"🔢 PID: {st.session_state.app_pid}")
        else:
            st.markdown('<p class="status-stopped">🔴 Application Stopped</p>', unsafe_allow_html=True)
        
        st.divider()
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("🚀 Start", type="primary", disabled=is_running, width='stretch'):
                if config_manager.start_application(config_manager.config_json_path):
                    st.success("✅ Started!")
                    time.sleep(1)
                    st.rerun()
        
        with col2:
            if st.button("🛑 Stop", type="secondary", disabled=not is_running, width='stretch'):
                if config_manager.stop_application():
                    st.success("✅ Stopped!")
                    time.sleep(1)
                    st.rerun()
        
        st.divider()
        
        st.header("📁 File Paths")
        st.text_input("JSON Config", value=config_manager.config_json_path, disabled=True)
        st.text_input("YAML Config", value=config_manager.config_yaml_path, disabled=True)
        
        if st.button("🔄 Reload Configs", width='stretch'):
            st.rerun()
            
        st.divider()
        
        st.header("🔧 Diagnostics")
        if st.button("🧪 Test Backend Connection", width='stretch'):
            with st.spinner("Testing backend connection..."):
                try:
                    json_config = config_manager.load_json_config()
                    zmq_address = json_config.get('ZEROMQ_ADDRESS', 'tcp://127.0.0.1:5555')
                    
                    async def test_connection():
                        try:
                            async with ZeroMQSender(zmq_address) as sender:
                                # Send a simple ping message
                                return await sender.send_single_order({
                                    'test': True,
                                    'message': 'connection_test'
                                })
                        except Exception:
                            return False
                    
                    success = run_async_in_thread(test_connection())
                    
                    if success:
                        st.success("✅ Backend connection successful!")
                    else:
                        st.error("❌ Backend connection failed!")
                        st.info("Make sure the backend application is running.")
                        
                except Exception as e:
                    st.error(f"❌ Connection test failed: {e}")
                    st.info("Check your ZeroMQ configuration and backend status.")
            
        st.divider()
        # --- NEW USER SESSION BLOCK (ADD THIS) ---
        st.header("👤 User Session")
        st.info(f"Logged in as: **{st.session_state.username}**")
        
        # Button to toggle password change view
        if st.button("🔑 Change Password", width='stretch'):
            st.session_state['show_password_change'] = True 
        
        if st.button("🚪 Logout", width='stretch'):
            config_manager = st.session_state.config_manager
            if config_manager.is_app_running():
                st.warning("Stopping application before logout...")
                config_manager.stop_application()
                # Refresh app running status
            st.session_state['logged_in'] = False
            del st.session_state['username']
            st.rerun()
            
    if st.session_state.get('show_password_change', False):
        render_user_management(config_manager)
    # Create tabs for different functionalities
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "⚙️ Application Settings",
        "📋 Strategy Config",
        "🔌 Adapter Config",
        "🗺️ Mappings",
        "🔄 Position Sync",
        "📝 Manual Order"
    ])
    
    with tab1:
        render_application_settings(config_manager)
    
    with tab2:
        render_strategy_config(config_manager)
    
    with tab3:
        render_adapter_config(config_manager)
    
    with tab4:
        render_mappings_config(config_manager)
    
    with tab5:
        render_position_correction(config_manager)
    
    with tab6:
        render_single_order(config_manager)


def render_application_settings(config_manager: ConfigManager):
    """Render application settings tab"""
    st.info("⚠️ Changes require application restart to take effect")
    
    config = config_manager.load_json_config()
    
    # Performance Settings
    with st.expander("⚡ Performance Settings", expanded=True):
        col1, col2 = st.columns(2)
        
        with col1:
            config['MAX_WORKERS'] = st.number_input(
                "Max Workers",
                value=config.get('MAX_WORKERS', 4),
                min_value=1,
                max_value=32,
                help="Number of worker threads for processing"
            )
            
            config['QUEUE_SIZE'] = st.number_input(
                "Queue Size",
                value=config.get('QUEUE_SIZE', 10000),
                min_value=100,
                max_value=100000,
                help="Maximum size of the processing queue"
            )
            
            config['BATCH_SIZE'] = st.number_input(
                "Batch Size",
                value=config.get('BATCH_SIZE', 50),
                min_value=1,
                max_value=1000,
                help="Number of orders to process in a batch"
            )
        
        with col2:
            config['PROCESSING_TIMEOUT'] = st.number_input(
                "Processing Timeout (seconds)",
                value=config.get('PROCESSING_TIMEOUT', 30),
                min_value=1,
                max_value=300,
                help="Timeout for processing a single order"
            )
            
            config['RETRY_ATTEMPTS'] = st.number_input(
                "Retry Attempts",
                value=config.get('RETRY_ATTEMPTS', 3),
                min_value=0,
                max_value=10,
                help="Number of retry attempts on failure"
            )
            
            config['RETRY_DELAY'] = st.number_input(
                "Retry Delay (seconds)",
                value=float(config.get('RETRY_DELAY', 1.0)),
                min_value=0.1,
                max_value=10.0,
                step=0.1,
                help="Delay between retry attempts"
            )
    
    # File Path Settings
    with st.expander("📁 File Path Settings", expanded=True):
        col1, col2 = st.columns(2)
        
        with col1:
            config['LOG_PATH'] = st.text_input(
                "Log Path",
                value=config.get('LOG_PATH', ''),
                help="Directory path for log files"
            )
            
            config['LOG_FILE_PATTERN'] = st.text_input(
                "Log File Pattern",
                value=config.get('LOG_FILE_PATTERN', '*.csv'),
                help="File pattern to match log files"
            )
        
        with col2:
            config['YAML_PATH'] = st.text_input(
                "YAML Config Path",
                value=config.get('YAML_PATH', ''),
                help="Path to YAML configuration file"
            )
    
    # Trading Hours Settings
    with st.expander("🕐 Trading Hours Configuration", expanded=True):
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.subheader("Regular Trading Hours")
            config['trading_start_time'] = st.text_input(
                "Start Time (HH:MM)",
                value=config.get('trading_start_time', '09:15'),
                help="Regular trading session start time"
            )
            
            config['trading_end_time'] = st.text_input(
                "End Time (HH:MM)",
                value=config.get('trading_end_time', '15:30'),
                help="Regular trading session end time"
            )
        
        with col2:
            st.subheader("Pre-market Session")
            config['enable_premarket'] = st.checkbox(
                "Enable Pre-market",
                value=config.get('enable_premarket', True)
            )
            
            if config['enable_premarket']:
                config['premarket_start'] = st.text_input(
                    "Pre-market Start (HH:MM)",
                    value=config.get('premarket_start', '09:00'),
                    help="Pre-market session start time"
                )
        
        with col3:
            st.subheader("Post-market Session")
            config['enable_postmarket'] = st.checkbox(
                "Enable Post-market",
                value=config.get('enable_postmarket', True)
            )
            
            if config['enable_postmarket']:
                config['postmarket_end'] = st.text_input(
                    "Post-market End (HH:MM)",
                    value=config.get('postmarket_end', '16:00'),
                    help="Post-market session end time"
                )
        
        st.subheader("Allowed Trading Days")
        weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        selected_days = st.multiselect(
            "Select Trading Days",
            options=list(range(7)),
            default=config.get('allowed_weekdays', [0, 1, 2, 3, 4]),
            format_func=lambda x: weekdays[x],
            help="Days of the week when trading is allowed"
        )
        config['allowed_weekdays'] = selected_days
    
    # Save Button
    st.divider()
    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        if st.button("💾 Save Configuration", type="primary", width='stretch'):
            if config_manager.save_json_config(config):
                st.success("✅ Configuration saved successfully!")
                time.sleep(1)
                st.rerun()
    
    with col2:
        if st.button("↩️ Reset to Defaults", width='stretch'):
            st.warning("This will reset all application settings to defaults")
            if st.button("⚠️ Confirm Reset"):
                config_manager.save_json_config(config_manager._get_default_json_config())
                st.rerun()

def render_strategy_config(config_manager: ConfigManager):
    """Render strategy configuration tab"""
    st.header("Strategy Configuration")
    st.info("💡 Manage your trading strategies and their webhooks")
    
    config = config_manager.load_yaml_config()
    
    if 'strategies' not in config:
        config['strategies'] = []
    
    # Add new strategy button
    col1, col2 = st.columns([3, 1])
    with col2:
        if st.button("➕ Add New Strategy", type="primary", width='stretch'):
            new_strategy = {
                'name': f"Strategy_{len(config['strategies']) + 1}",
                'description': "Enter strategy description here.",
                'tradetron_urls': [],
                'algotest_urls': [],
                'active': True
            }
            config['strategies'].append(new_strategy)
            config_manager.save_yaml_config(config)
            st.rerun()
    
    # Display existing strategies
    if not config['strategies']:
        st.warning("📭 No strategies configured. Click 'Add New Strategy' to create one.")
    else:
        for i, strategy in enumerate(config['strategies']):
            strategy['description'] = strategy.get('description', '') 
            status_icon = "✅" if strategy.get('active', True) else "⏸️"
            expander_title = f"{status_icon} {strategy.get('name', f'Strategy_{i+1}')}"
            desc_snippet = strategy['description'].replace('\n', ' ')
            if desc_snippet:
                if len(desc_snippet) > 50: # Limit snippet length
                    desc_snippet = desc_snippet[:50].strip() + '...'
                # This makes the description visible on the "drop down" (expander)
                expander_title = f"{status_icon} **{strategy.get('name', f'Strategy_{i+1}')}** - *{desc_snippet}*"
            else:
                expander_title = f"{status_icon} **{strategy.get('name', f'Strategy_{i+1}')}**"
                    
                    
            with st.expander(expander_title, expanded=False):
                
                # ADDED: Input field for the description
                strategy['description'] = st.text_area(
                    "Strategy Description",
                    value=strategy['description'],
                    key=f"strat_desc_{i}",
                    height=70,
                    help="A detailed description of the strategy's purpose or logic."
                )
                
                st.markdown("---") # ADDED separator for cleaner UI
                col1, col2 = st.columns([3, 1])
                
                with col1:
                    strategy['name'] = st.text_input(
                        "Strategy Name",
                        value=strategy.get('name', ''),
                        key=f"strat_name_{i}",
                        help="Unique name for this strategy"
                    )
                
                with col2:
                    strategy['active'] = st.checkbox(
                        "Active",
                        value=strategy.get('active', True),
                        key=f"strat_active_{i}",
                        help="Enable/disable this strategy"
                    )
                
                # Tradetron URLs Section
                st.subheader("🔷 Tradetron Webhooks")
                tradetron_urls = strategy.get('tradetron_urls', [])
                
                if not tradetron_urls:
                    st.info("No Tradetron URLs configured")
                
                for j, url_config in enumerate(tradetron_urls):
                    col1, col2, col3 = st.columns([6, 2, 1])
                    
                    with col1:
                        url_config['url'] = st.text_input(
                            f"Tradetron URL #{j+1}",
                            value=url_config.get('url', ''),
                            key=f"tt_url_{i}_{j}",
                            help="Tradetron webhook URL or ID"
                        )
                    
                    with col2:
                        url_config['multiplier'] = st.number_input(
                            f"Multiplier #{j+1}",
                            value=url_config.get('multiplier', 1),
                            min_value=1,
                            max_value=100,
                            key=f"tt_mult_{i}_{j}",
                            help="Order quantity multiplier"
                        )
                    
                    with col3:
                        st.write("")
                        st.write("")
                        if st.button("🗑️", key=f"del_tt_{i}_{j}"):
                            tradetron_urls.pop(j)
                            config_manager.save_yaml_config(config)
                            st.rerun()
                
                if st.button(f"➕ Add Tradetron URL", key=f"add_tt_{i}"):
                    tradetron_urls.append({'url': '', 'multiplier': 1})
                    config_manager.save_yaml_config(config)
                    st.rerun()
                
                st.divider()
                
                # Algotest URLs Section
                st.subheader("🔶 Algotest Webhooks")
                algotest_urls = strategy.get('algotest_urls', [])
                
                if not algotest_urls:
                    st.info("No Algotest URLs configured")
                
                for j, url_config in enumerate(algotest_urls):
                    col1, col2, col3 = st.columns([6, 2, 1])
                    
                    with col1:
                        url_config['url'] = st.text_input(
                            f"Algotest URL #{j+1}",
                            value=url_config.get('url', ''),
                            key=f"at_url_{i}_{j}",
                            help="Algotest webhook URL"
                        )
                    
                    with col2:
                        url_config['multiplier'] = st.number_input(
                            f"Multiplier #{j+1}",
                            value=url_config.get('multiplier', 1),
                            min_value=1,
                            max_value=100,
                            key=f"at_mult_{i}_{j}",
                            help="Order quantity multiplier"
                        )
                    
                    with col3:
                        st.write("")
                        st.write("")
                        if st.button("🗑️", key=f"del_at_{i}_{j}"):
                            algotest_urls.pop(j)
                            config_manager.save_yaml_config(config)
                            st.rerun()
                
                if st.button(f"➕ Add Algotest URL", key=f"add_at_{i}"):
                    algotest_urls.append({'url': '', 'multiplier': 1})
                    config_manager.save_yaml_config(config)
                    st.rerun()
                
                st.divider()
                
                # Delete strategy button
                if st.button(
                    f"🗑️ Delete Strategy: {strategy.get('name', '')}",
                    key=f"del_strat_{i}",
                    type="secondary",
                    width='stretch'
                ):
                    config['strategies'].pop(i)
                    config_manager.save_yaml_config(config)
                    st.rerun()
    
    # Save button
    st.divider()
    if st.button("💾 Save All Strategies", type="primary", width='stretch'):
        if config_manager.save_yaml_config(config):
            st.success("✅ Strategies saved successfully!")
            time.sleep(1)
            st.rerun()



def render_adapter_config(config_manager: "ConfigManager"):
    """Render adapter configuration tab"""
    st.header("Adapter Configuration")
    st.info("🔌 Configure integration adapters for different trading platforms")
    
    config = config_manager.load_json_config()
    
    # Tradetron Adapter
    with st.expander("🔷 Tradetron Adapter Settings", expanded=True):
        col1, col2 = st.columns([1, 3])
        
        with col1:
            config['ENABLE_TRADETRON'] = st.checkbox(
                "Enable Tradetron",
                value=config.get('ENABLE_TRADETRON', True),
                help="Enable/disable Tradetron integration"
            )
        
        if config['ENABLE_TRADETRON']:
            if 'TRADETRON_CONFIG' not in config:
                config['TRADETRON_CONFIG'] = {}
            
            tt_config = config['TRADETRON_CONFIG']
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                tt_config['TIMEOUT'] = st.number_input(
                    "Request Timeout (seconds)",
                    value=tt_config.get('TIMEOUT', 10),
                    min_value=1,
                    max_value=60,
                    key="tt_timeout",
                    help="API request timeout"
                )
                
                tt_config['BASE_URL'] = st.text_input(
                    "Base URL",
                    value=tt_config.get('BASE_URL', 'https://api.tradetron.tech/api'),
                    key="tt_base_url",
                    help="Tradetron API base URL"
                )
                
                tt_config['METHOD'] = st.selectbox(
                    "HTTP Method",
                    options=['GET', 'POST'],
                    index=0 if tt_config.get('METHOD', 'GET') == 'GET' else 1,
                    key="tt_method"
                )
            
            with col2:
                tt_config['RATE_LIMITER_ACTIVE'] = st.checkbox(
                    "Enable Rate Limiting",
                    value=tt_config.get('RATE_LIMITER_ACTIVE', True),
                    key="tt_rate_limiter",
                    help="Enable rate limiting for API requests"
                )
                
                tt_config['RATE_LIMIT'] = st.number_input(
                    "Rate Limit (requests)",
                    value=tt_config.get('RATE_LIMIT', 30),
                    min_value=1,
                    max_value=1000,
                    key="tt_rate_limit",
                    help="Maximum requests allowed"
                )
                
                tt_config['RATE_LIMIT_PERIOD'] = st.number_input(
                    "Rate Limit Period (seconds)",
                    value=tt_config.get('RATE_LIMIT_PERIOD', 60),
                    min_value=1,
                    max_value=3600,
                    key="tt_rate_period",
                    help="Time window for rate limit"
                )
            
            with col3:
                tt_config['GROUPING_ENABLED'] = st.checkbox(
                    "Enable Grouping",
                    value=tt_config.get('GROUPING_ENABLED', True),
                    key="tt_grouping",
                    help="Enable order grouping"
                )
                
                tt_config['GROUP_LIMIT'] = st.number_input(
                    "Group Limit",
                    value=tt_config.get('GROUP_LIMIT', 40),
                    min_value=1,
                    max_value=1000,
                    key="tt_group_limit",
                    help="Maximum orders per group"
                )
                
                tt_config['COUNTER_SIZE'] = st.number_input(
                    "Variable Range",
                    value=tt_config.get('COUNTER_SIZE', 10),
                    min_value=1,
                    max_value=100,
                    key="tt_counter_size",
                    help="Size of the request counter"
                )
                
                order_delay_input = st.number_input(
                        "Order Delay (seconds)",
                        value=float(order_delay) if (order_delay := tt_config.get('ORDER_DELAY_SECONDS')) is not None else 0.0,
                        min_value=0.0,
                        max_value=10.0,
                        step=0.1,
                        key="tt_order_delay",
                        help="Delay between orders"
                    )
                tt_config['ORDER_DELAY_SECONDS'] = round(order_delay_input, 2)
                
    # Algotest Adapter
    with st.expander("🔶 Algotest Adapter Settings", expanded=True):
        col1, col2 = st.columns([1, 3])
        
        with col1:
            config['ENABLE_ALGOTEST'] = st.checkbox(
                "Enable Algotest",
                value=config.get('ENABLE_ALGOTEST', False),
                help="Enable/disable Algotest integration"
            )
        
        if config['ENABLE_ALGOTEST']:
            if 'ALGOTEST_CONFIG' not in config:
                config['ALGOTEST_CONFIG'] = {}
            
            at_config = config['ALGOTEST_CONFIG']
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                at_config['TIMEOUT'] = st.number_input(
                    "Request Timeout (seconds)",
                    value=at_config.get('TIMEOUT', 10),
                    min_value=1,
                    max_value=60,
                    key="at_timeout",
                    help="API request timeout"
                )
                
                at_config['BASE_URL'] = st.text_input(
                    "Base URL",
                    value=at_config.get('BASE_URL', 'https://api.algotest.in'),
                    key="at_base_url",
                    help="Algotest API base URL"
                )
                
                at_config['METHOD'] = st.selectbox(
                    "HTTP Method",
                    options=['GET', 'POST'],
                    index=0 if at_config.get('METHOD', 'GET') == 'GET' else 1,
                    key="at_method"
                )
            
            with col2:
                at_config['RATE_LIMITER_ACTIVE'] = st.checkbox(
                    "Enable Rate Limiting",
                    value=at_config.get('RATE_LIMITER_ACTIVE', False),
                    key="at_rate_limiter",
                    help="Enable rate limiting for API requests"
                )
                
                at_config['RATE_LIMIT'] = st.number_input(
                    "Rate Limit (requests)",
                    value=at_config.get('RATE_LIMIT', 0),
                    min_value=0,
                    max_value=1000,
                    key="at_rate_limit",
                    help="Maximum requests allowed"
                )
                
                at_config['RATE_LIMIT_PERIOD'] = st.number_input(
                    "Rate Limit Period (seconds)",
                    value=at_config.get('RATE_LIMIT_PERIOD', 60),
                    min_value=1,
                    max_value=3600,
                    key="at_rate_period",
                    help="Time window for rate limit"
                )
            
            with col3:
                at_config['GROUPING_ENABLED'] = st.checkbox(
                    "Enable Grouping",
                    value=at_config.get('GROUPING_ENABLED', False),
                    key="at_grouping",
                    help="Enable order grouping"
                )
                
                at_config['GROUP_LIMIT'] = st.number_input(
                    "Group Limit",
                    value=at_config.get('GROUP_LIMIT', 0),
                    min_value=0,
                    max_value=1000,
                    key="at_group_limit",
                    help="Maximum orders per group"
                )
                
                at_config['ALGOTEST_COUNTER_SIZE'] = st.number_input(
                    "Variable Range",
                    value=at_config.get('ALGOTEST_COUNTER_SIZE', 6),
                    min_value=1,
                    max_value=100,
                    key="at_counter_size",
                    help="Size of the request counter"
                )
                
                # CORRECTED THIS BLOCK
                order_delay_input = st.number_input(
                        "Order Delay (seconds)",
                        value=float(order_delay) if (order_delay := at_config.get('ORDER_DELAY_SECONDS')) is not None else 0.0,
                        min_value=0.0,
                        max_value=10.0,
                        step=0.1,
                        key="at_order_delay",
                        help="Delay between orders"
                    )
                at_config['ORDER_DELAY_SECONDS'] = round(order_delay_input, 2)
    
    # Save Button
    st.divider()
    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        if st.button("💾 Save Adapter Config", type="primary", width='stretch'):
            if config_manager.save_json_config(config):
                st.success("✅ Adapter configuration saved successfully!")
                time.sleep(1)
                st.rerun()


def render_mappings_config(config_manager: ConfigManager):
    """Render mappings configuration tab"""
    st.header("Mappings Configuration")
    st.info("🗺️ Manage index mappings, lot sizes, and monthly expiry dates")
    
    config = config_manager.load_yaml_config()
    
    # Index Mappings Section
    with st.expander("📊 Index Mappings", expanded=True):
        st.write("Map index names to their numeric identifiers")
        
        if 'index_mappings' not in config:
            config['index_mappings'] = {}
        
        # Add new index mapping
        col1, col2, col3 = st.columns([2, 2, 1])
        with col1:
            new_index_name = st.text_input("New Index Name", key="new_index_name")
        with col2:
            new_index_value = st.text_input("Index ID", key="new_index_value")
        with col3:
            st.write("")
            st.write("")
            if st.button("➕ Add", key="add_index_mapping"):
                if new_index_name and new_index_value:
                    config['index_mappings'][new_index_name] = new_index_value
                    config_manager.save_yaml_config(config)
                    st.rerun()
        
        st.divider()
        
        # Display existing mappings
        if config['index_mappings']:
            for idx, (key, value) in enumerate(list(config['index_mappings'].items())):
                col1, col2, col3 = st.columns([2, 2, 1])
                
                with col1:
                    new_key = st.text_input(
                        f"Index Name",
                        value=key,
                        key=f"idx_map_key_{idx}",
                        label_visibility="collapsed"
                    )
                
                with col2:
                    new_value = st.text_input(
                        f"Index ID",
                        value=str(value),
                        key=f"idx_map_val_{idx}",
                        label_visibility="collapsed"
                    )
                
                with col3:
                    if st.button("🗑️", key=f"del_idx_map_{idx}"):
                        del config['index_mappings'][key]
                        config_manager.save_yaml_config(config)
                        st.rerun()
                
                # Update if changed
                if new_key != key or new_value != value:
                    if new_key != key:
                        del config['index_mappings'][key]
                    config['index_mappings'][new_key] = new_value
        else:
            st.info("No index mappings configured")
    
    # Lot Sizes Section
    with st.expander("📦 Lot Sizes", expanded=True):
        st.write("Configure lot sizes for different instruments")
        
        if 'lot_sizes' not in config:
            config['lot_sizes'] = {}
        
        # Add new lot size
        col1, col2, col3 = st.columns([2, 2, 1])
        with col1:
            new_lot_instrument = st.text_input("Instrument Name", key="new_lot_instrument")
        with col2:
            new_lot_size = st.number_input("Lot Size", min_value=1, value=25, key="new_lot_size")
        with col3:
            st.write("")
            st.write("")
            if st.button("➕ Add", key="add_lot_size"):
                if new_lot_instrument:
                    config['lot_sizes'][new_lot_instrument] = new_lot_size
                    config_manager.save_yaml_config(config)
                    st.rerun()
        
        st.divider()
        
        # Display existing lot sizes
        if config['lot_sizes']:
            for idx, (key, value) in enumerate(list(config['lot_sizes'].items())):
                col1, col2, col3 = st.columns([2, 2, 1])
                
                with col1:
                    new_key = st.text_input(
                        f"Instrument",
                        value=key,
                        key=f"lot_key_{idx}",
                        label_visibility="collapsed"
                    )
                
                with col2:
                    new_value = st.number_input(
                        f"Lot Size",
                        value=int(value),
                        min_value=1,
                        key=f"lot_val_{idx}",
                        label_visibility="collapsed"
                    )
                
                with col3:
                    if st.button("🗑️", key=f"del_lot_{idx}"):
                        del config['lot_sizes'][key]
                        config_manager.save_yaml_config(config)
                        st.rerun()
                
                # Update if changed
                if new_key != key or new_value != value:
                    if new_key != key:
                        del config['lot_sizes'][key]
                    config['lot_sizes'][new_key] = new_value
        else:
            st.info("No lot sizes configured")
    
    # Monthly Expiry Section
    with st.expander("📅 Monthly Expiry Dates", expanded=True):
        st.write("Configure monthly expiry dates for different instruments")
        
        if 'monthly_expiry' not in config:
            config['monthly_expiry'] = {}
        
        # Add new instrument for expiry
        col1, col2 = st.columns([3, 1])
        with col1:
            new_expiry_instrument = st.text_input("New Instrument", key="new_expiry_instrument")
        with col2:
            st.write("")
            st.write("")
            if st.button("➕ Add Instrument", key="add_expiry_instrument"):
                if new_expiry_instrument and new_expiry_instrument not in config['monthly_expiry']:
                    config['monthly_expiry'][new_expiry_instrument] = {}
                    config_manager.save_yaml_config(config)
                    st.rerun()
        
        st.divider()
        
        # Display and edit existing expiry configurations
        if config['monthly_expiry']:
            for instrument_idx, (instrument, months) in enumerate(list(config['monthly_expiry'].items())):
                with st.container():
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        st.subheader(f"📈 {instrument}")
                    with col2:
                        if st.button("🗑️ Delete", key=f"del_expiry_inst_{instrument_idx}"):
                            del config['monthly_expiry'][instrument]
                            config_manager.save_yaml_config(config)
                            st.rerun()
                    
                    # Add new month for this instrument
                    col1, col2, col3 = st.columns([1, 2, 1])
                    with col1:
                        new_month = st.text_input(
                            "Month (e.g., JAN)",
                            key=f"new_month_{instrument_idx}",
                            max_chars=3
                        ).upper()
                    with col2:
                        new_expiry_date = st.text_input(
                            "Expiry Date (YY-MM-DD)",
                            key=f"new_expiry_date_{instrument_idx}",
                            placeholder="25-12-31"
                        )
                    with col3:
                        st.write("")
                        st.write("")
                        if st.button("➕ Add", key=f"add_month_{instrument_idx}"):
                            if new_month and new_expiry_date:
                                if months is None:
                                    config['monthly_expiry'][instrument] = {}
                                config['monthly_expiry'][instrument][new_month] = new_expiry_date
                                config_manager.save_yaml_config(config)
                                st.rerun()
                    
                    # Display existing months
                    if months:
                        for month_idx, (month, date) in enumerate(list(months.items())):
                            col1, col2, col3 = st.columns([1, 2, 1])
                            
                            with col1:
                                new_month_key = st.text_input(
                                    "Month",
                                    value=month,
                                    key=f"month_key_{instrument_idx}_{month_idx}",
                                    label_visibility="collapsed"
                                )
                            
                            with col2:
                                new_date_value = st.text_input(
                                    "Date",
                                    value=date,
                                    key=f"month_date_{instrument_idx}_{month_idx}",
                                    label_visibility="collapsed"
                                )
                            
                            with col3:
                                if st.button("🗑️", key=f"del_month_{instrument_idx}_{month_idx}"):
                                    del config['monthly_expiry'][instrument][month]
                                    config_manager.save_yaml_config(config)
                                    st.rerun()
                            
                            # Update if changed
                            if new_month_key != month or new_date_value != date:
                                if new_month_key != month:
                                    del config['monthly_expiry'][instrument][month]
                                config['monthly_expiry'][instrument][new_month_key] = new_date_value
                    else:
                        st.info(f"No expiry dates configured for {instrument}")
                    
                    st.divider()
        else:
            st.info("No monthly expiry configurations")
    
    # Save Button
    st.divider()
    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        if st.button("💾 Save All Mappings", type="primary", width='stretch'):
            if config_manager.save_yaml_config(config):
                st.success("✅ Mappings saved successfully!")
                time.sleep(1)
                st.rerun()
    
    with col2:
        if st.button("📥 Export Config", width='stretch'):
            st.download_button(
                label="Download YAML",
                data=yaml.dump(config, default_flow_style=False, indent=2),
                file_name=f"config_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yaml",
                mime="text/yaml",
                width='stretch'
            )



def render_position_correction(config_manager: ConfigManager):
    """Render position correction tab"""
    st.header("Position Correction & Sync")
    st.info("🔄 Compare Stoxxo positions with Order Book and sync discrepancies.")
    
    # Load configs to get strategies
    yaml_config = config_manager.load_yaml_config()
    strategies = [s['name'] for s in yaml_config.get('strategies', []) if s.get('active', True)]
    
    if not strategies:
        st.warning("No active strategies found. Please configure strategies first.")
        return

    col1, col2 = st.columns([1, 2])
    
    with col1:
        selected_strategy = st.selectbox("Select Strategy", strategies)
        
        uploaded_file = st.file_uploader("Upload Stoxxo Positions CSV", type=['csv'])
        
    if uploaded_file and selected_strategy:
        try:
            logger.info(f"Processing CSV: {uploaded_file.name} ({uploaded_file.size} bytes) for strategy: {selected_strategy}")
            
            # Reset file pointer to beginning (important!)
            uploaded_file.seek(0)
            
            # Parse CSV with correct config path
            stoxxo_positions, errors = parse_stoxxo_csv(uploaded_file, config_path=config_manager.config_yaml_path)
            logger.info(f"Parsed {len(stoxxo_positions)} positions with {len(errors)} errors")
            
            if errors:
                logger.warning(f"CSV parsing errors: {errors}")
                with st.expander("⚠️ CSV Parsing Errors", expanded=True):
                    for err in errors:
                        st.error(err)
            
            if stoxxo_positions:
                # Filter positions by selected strategy BEFORE displaying
                filtered_positions = [pos for pos in stoxxo_positions if pos['strategy'] == selected_strategy]
                
                if not filtered_positions:
                    available_strategies = list(set([pos['strategy'] for pos in stoxxo_positions]))
                    logger.warning(f"No positions for '{selected_strategy}'. Available: {available_strategies}")
                    st.warning(f"⚠️ No positions found for strategy '{selected_strategy}' in the uploaded CSV.")
                    st.info(f"Found {len(stoxxo_positions)} positions for other strategies. Please select the correct strategy.")
                    st.info(f"Available strategies in CSV: {', '.join(available_strategies)}")
                    return
                
                st.subheader(f"Preview Uploaded Positions for {selected_strategy}")
                st.info(f"Showing {len(filtered_positions)} positions out of {len(stoxxo_positions)} total positions in CSV")
                st.dataframe(pd.DataFrame(filtered_positions))
                
                if st.button("Compare Positions", type="primary"):
                    with st.spinner("Fetching order book positions..."):
                        try:
                            # Initialize client
                            json_config = config_manager.load_json_config()
                            db_path_config = json_config.get('ORDER_BOOK_DB_PATH', 'order_book.db')
                            if Path(db_path_config).is_absolute():
                                db_path = db_path_config
                            else:
                                db_path = str(config_manager.path_resolver.get_database_path(db_path_config))
                            
                            # Check if database file exists
                            if not Path(db_path).exists():
                                st.error(f"❌ Database file not found: {db_path}")
                                st.info("Please ensure the backend application has been started at least once to create the database.")
                                return
                            
                            client = OrderBookClient(db_path)
                            
                            # Add progress indicator
                            progress_bar = st.progress(0)
                            status_text = st.empty()
                            
                            status_text.text("Connecting to database...")
                            progress_bar.progress(25)
                            
                            # Use async helper to avoid event loop conflicts
                            status_text.text("Querying positions...")
                            progress_bar.progress(50)
                            
                            orderbook_positions = run_async_in_thread(client.query_positions(selected_strategy))
                            
                            status_text.text("Calculating differences...")
                            progress_bar.progress(75)
                            
                            # Calculate differences using ONLY filtered positions
                            differences = calculate_differences(filtered_positions, orderbook_positions)
                            logger.info(f"Comparison complete: {len(differences)} discrepancies found")
                            
                            progress_bar.progress(100)
                            status_text.text("Comparison complete!")
                            
                            # Store in session state
                            st.session_state.position_differences = differences
                            st.session_state.comparison_done = True
                            st.session_state.selected_strategy = selected_strategy
                            
                            # Clear progress indicators
                            progress_bar.empty()
                            status_text.empty()
                            
                        except TimeoutError:
                            st.error("❌ Operation timed out. The database query took too long.")
                            st.info("This might indicate the backend application is not responding or the database is locked.")
                        except Exception as e:
                            logger.error(f"Error during position comparison: {e}")
                            st.error(f"❌ Error comparing positions: {e}")
                            st.info("Please ensure the backend application is running and the database is accessible.")
            else:
                st.warning("No valid positions found in CSV file")
                        
        except ValueError as ve:
            logger.error(f"ValueError processing file: {ve}", exc_info=True)
            st.error(f"❌ Validation Error: {ve}")
            with st.expander("🔍 Error Details"):
                st.code(str(ve))
        except pd.errors.ParserError as pe:
            logger.error(f"CSV Parser Error: {pe}", exc_info=True)
            st.error(f"❌ CSV Format Error: {pe}")
            st.info("Please ensure your CSV has columns: Symbol, Net Qty, UserID")
        except Exception as e:
            logger.error(f"Unexpected error processing file: {e}", exc_info=True)
            st.error(f"❌ Error processing file: {type(e).__name__}: {e}")
            with st.expander("🔍 Full Error Details"):
                import traceback
                st.code(traceback.format_exc())
            
    # Display Comparison l̥
    if st.session_state.get('comparison_done', False) and 'position_differences' in st.session_state:
        st.divider()
        strategy_name = st.session_state.get('selected_strategy', 'Unknown')
        st.subheader(f"Comparison Results for {strategy_name}")
        
        differences = st.session_state.position_differences
        
        if not differences:
            st.success(f"✅ All positions are in sync for strategy '{strategy_name}'! No discrepancies found.")
        else:
            st.warning(f"⚠️ Found {len(differences)} discrepancies for strategy '{strategy_name}'.")
            
            # Create DataFrame for display
            diff_df = pd.DataFrame(differences)
            
            # Format for display
            display_cols = [
                'symbol', 'option_type', 'strike', 'expiry', 
                'net_qty', 'orderbook_qty', 'difference', 'order_type', 'quantity'
            ]
            
            # Rename columns for better readability
            column_config = {
                'net_qty': 'Stoxxo Qty',
                'orderbook_qty': 'Book Qty',
                'difference': 'Diff',
                'order_type': 'Action',
                'quantity': 'Order Qty'
            }
            
            # Style the dataframe to highlight differences
            st.dataframe(
                diff_df[display_cols].rename(columns=column_config),
                width='stretch'
            )
            
            st.divider()
            col1, col2 = st.columns([3, 1])
            with col2:
                if st.button("🚀 Sync Orders", type="primary", width='stretch'):
                    with st.spinner(f"Sending synchronization orders for {strategy_name}..."):
                        try:
                            # Add progress indicator
                            progress_bar = st.progress(0)
                            status_text = st.empty()
                            
                            status_text.text("Preparing orders...")
                            progress_bar.progress(20)
                            
                            # Prepare orders for sending - all should be for the selected strategy
                            orders_to_send = []
                            for diff in differences:
                                # Double-check strategy matches (safety check)
                                if diff['strategy'] != strategy_name:
                                    logger.warning(f"Skipping order for wrong strategy: {diff['strategy']} (expected {strategy_name})")
                                    continue
                                    
                                orders_to_send.append({
                                    'strategy': diff['strategy'],
                                    'index': diff['index'],
                                    'strike': diff['strike'],
                                    'option_type': diff['option_type'],
                                    'expiry': diff['expiry'],
                                    'quantity': diff['quantity'],
                                    'order_type': diff['order_type'],
                                    'exchange': 'NFO', # Default
                                    'product': 'NRML'  # Default
                                })
                            
                            if not orders_to_send:
                                progress_bar.empty()
                                status_text.empty()
                                st.error("❌ No valid orders to send after filtering.")
                                return
                            
                            status_text.text("Connecting to backend...")
                            progress_bar.progress(40)
                            
                            # Initialize sender
                            json_config = config_manager.load_json_config()
                            zmq_address = json_config.get('ZEROMQ_ADDRESS')
                            
                            if not zmq_address:
                                progress_bar.empty()
                                status_text.empty()
                                st.error("❌ ZEROMQ_ADDRESS not configured in config.json")
                                return
                            
                            async def send_sync():
                                async with ZeroMQSender(zmq_address) as sender:
                                    return await sender.send_orders(orders_to_send)
                            
                            status_text.text(f"Sending {len(orders_to_send)} orders...")
                            progress_bar.progress(70)
                            
                            # Use async helper to avoid event loop conflicts
                            success = run_async_in_thread(send_sync())
                            
                            progress_bar.progress(100)
                            status_text.text("Orders sent!")
                            
                            # Clear progress indicators
                            progress_bar.empty()
                            status_text.empty()
                            
                            if success:
                                st.success(f"✅ Successfully sent {len(orders_to_send)} orders for synchronization of strategy '{strategy_name}'!")
                                # Clear state
                                del st.session_state.position_differences
                                del st.session_state.selected_strategy
                                st.session_state.comparison_done = False
                                time.sleep(2)
                                st.rerun()
                            else:
                                st.error("❌ Failed to send orders. Check if main application is running.")
                                
                        except TimeoutError:
                            st.error("❌ Operation timed out. The order sending took too long.")
                            st.info("This might indicate the backend application is not responding.")
                        except Exception as e:
                            logger.error(f"Error sending sync orders: {e}")
                            st.error(f"❌ Error sending orders: {e}")
                            st.info("Please ensure the backend application is running and ZeroMQ is accessible.")

def render_single_order(config_manager: ConfigManager):
    """Render enhanced single order submission tab with proper dropdowns"""
    st.header("Manual Order Entry")
    st.info("📝 Manually submit a single order to the system.")
    
    # Load configs
    yaml_config = config_manager.load_yaml_config()
    strategies = [s['name'] for s in yaml_config.get('strategies', []) if s.get('active', True)]
    
    # Get indices from monthly_expiry section
    monthly_expiry = yaml_config.get('monthly_expiry', {})
    indices = list(monthly_expiry.keys()) if monthly_expiry else ["NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"]
    
    if not strategies:
        st.warning("No active strategies found.")
        return
        
    with st.form("single_order_form"):
        col1, col2 = st.columns(2)
        
        with col1:
            strategy = st.selectbox("Strategy", strategies, help="Select trading strategy")
            index = st.selectbox("Index", indices, help="Select index from config")
            option_type = st.selectbox("Option Type", ["CE", "PE"], help="Call or Put option")
            strike = st.number_input("Strike Price", min_value=0, step=50, help="Strike price (integer)")
            
        with col2:
            # Expiry with validation
            expiry_date = st.date_input("Expiry Date", help="Format will be validated as YYYY-MM-DD")
            quantity = st.number_input("Quantity", min_value=1, step=1, help="Order quantity")
            order_type = st.selectbox("Order Type", ["BUY", "SELL"], help="Buy or Sell")
            
        submitted = st.form_submit_button("Submit Order", type="primary", width='stretch')
        
        if submitted:
            try:
                # Validate expiry format (YYYY-MM-DD)
                expiry_str = expiry_date.strftime('%Y-%m-%d')
                
                # Validate strike is integer
                if strike <= 0:
                    st.error("❌ Strike price must be greater than 0")
                    return
                
                # Validate quantity
                if quantity <= 0:
                    st.error("❌ Quantity must be greater than 0")
                    return
                
                # Create order dictionary for ZeroMQ
                order = {
                    'strategy': strategy,
                    'index': index,
                    'strike': str(int(strike)),
                    'option_type': option_type,
                    'expiry': expiry_str,
                    'quantity': int(quantity),
                    'order_type': order_type,
                    'exchange': 'NFO',
                    'product': 'NRML'
                }
                
                # Display order preview
                with st.expander("📋 Order Preview", expanded=True):
                    st.json(order)
                    symbol = f"{index}{int(strike)}{option_type}{expiry_date.strftime('%d%b%Y').upper()}"
                    st.success(f"**Symbol**: {symbol}")
                
                # Send order via ZeroMQ
                json_config = config_manager.load_json_config()
                zmq_address = json_config.get('ZEROMQ_ADDRESS')
                
                if not zmq_address:
                    st.error("❌ ZEROMQ_ADDRESS not configured in config.json")
                    return
                
                async def send_single():
                    async with ZeroMQSender(zmq_address) as sender:
                        return await sender.send_single_order(order)
                
                # Add progress indicator for single order
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                try:
                    status_text.text("Validating order...")
                    progress_bar.progress(25)
                    
                    status_text.text("Connecting to backend...")
                    progress_bar.progress(50)
                    
                    status_text.text("Sending order...")
                    progress_bar.progress(75)
                    
                    # Use async helper to avoid event loop conflicts
                    success = run_async_in_thread(send_single())
                    
                    progress_bar.progress(100)
                    status_text.text("Order sent!")
                    
                    # Clear progress indicators
                    progress_bar.empty()
                    status_text.empty()
                    
                    if success:
                        st.success(f"✅ Order submitted successfully: {order_type} {quantity} {symbol}")
                        st.info("The order has been sent to the main application for processing.")
                    else:
                        st.error("❌ Failed to submit order. Check if main application is running.")
                        
                except TimeoutError:
                    progress_bar.empty()
                    status_text.empty()
                    st.error("❌ Operation timed out. The order submission took too long.")
                    st.info("This might indicate the backend application is not responding.")
                except Exception as e:
                    progress_bar.empty()
                    status_text.empty()
                    logger.error(f"Error sending single order: {e}")
                    st.error(f"❌ Error submitting order: {e}")
                    st.info("Please ensure the backend application is running and ZeroMQ is accessible.")
                    
            except Exception as e:
                st.error(f"Error submitting order: {e}")


if __name__ == "__main__":
    main()

