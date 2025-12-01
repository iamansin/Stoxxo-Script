import asyncio
from loguru import logger
import signal
import json
import sys
import platform
from pathlib import Path

# Fix import path: ensure parent directory is in sys.path
_current_file = Path(__file__).resolve()
_app_root = _current_file.parent.parent.parent
if str(_app_root) not in sys.path:
    sys.path.insert(0, str(_app_root))

from app.engine.core.main import OrderProcessingSystem
from app.engine.core.config import Config
from app.utils.path_resolver import PathResolver

#  "LOG_PATH": "C:/Program Files (x86)/Stoxxo/Logs",

def load_config_from_json(config_path: str, path_resolver: PathResolver) -> Config:
    """Load configuration from JSON file and resolve paths using PathResolver"""
    try:
        with open(config_path, 'r') as f:
            config_data = json.load(f)
        
        # Resolve LOG_PATH using PathResolver
        if 'LOG_PATH' in config_data:
            log_path_value = config_data['LOG_PATH']
            # If it's a relative path, resolve it using PathResolver
            if not Path(log_path_value).is_absolute():
                # If the value is just "logs", use the base logs directory
                # Otherwise treat it as a subdirectory
                if log_path_value == "logs":
                    config_data['LOG_PATH'] = path_resolver.logs_dir
                else:
                    config_data['LOG_PATH'] = path_resolver.get_log_path(log_path_value)
            else:
                config_data['LOG_PATH'] = Path(log_path_value)
        
        # Resolve YAML_PATH using PathResolver
        if 'YAML_PATH' in config_data:
            yaml_path_value = config_data['YAML_PATH']
            # If it's a relative path, resolve it using PathResolver
            if not Path(yaml_path_value).is_absolute():
                # Extract just the filename if it includes a path
                yaml_filename = Path(yaml_path_value).name
                config_data['YAML_PATH'] = path_resolver.get_config_path(yaml_filename)
            else:
                config_data['YAML_PATH'] = Path(yaml_path_value)
        
        # Resolve ORDER_BOOK_DB_PATH using PathResolver
        if 'ORDER_BOOK_DB_PATH' in config_data:
            db_path_value = config_data['ORDER_BOOK_DB_PATH']
            # If it's a relative path, resolve it using PathResolver
            if not Path(db_path_value).is_absolute():
                # Extract just the filename
                db_filename = Path(db_path_value).name
                config_data['ORDER_BOOK_DB_PATH'] = str(path_resolver.get_database_path(db_filename))
            # Keep as string since Config expects ORDER_BOOK_DB_PATH as string
                
        # Create config instance with the loaded data
        return Config(**config_data)
    except Exception as e:
        logger.error(f"Error loading config from {config_path}: {e}")
        raise

async def main():
    """Main entry point for the application"""
    # Check for config file argument
    if len(sys.argv) < 2:
        logger.error("Config file path argument is required! Usage: python app.py /path/to/config.json")
        sys.exit(1)
    
    config_path = sys.argv[1]
    logger.info(f"Loading configuration from: {config_path}")
    
    # Initialize PathResolver with application root
    # The app root is two levels up from this file (app/engine/app.py -> app/)
    app_root = Path(__file__).resolve().parent.parent.parent
    path_resolver = PathResolver(app_root)
    logger.info(f"Application root: {app_root}")
    
    try:
        config = load_config_from_json(config_path, path_resolver)
        logger.info("Configuration loaded successfully")
        logger.info(f"Resolved LOG_PATH: {config.LOG_PATH}")
        logger.info(f"Resolved YAML_PATH: {config.YAML_PATH}")
        logger.info(f"Resolved ORDER_BOOK_DB_PATH: {config.ORDER_BOOK_DB_PATH}")
    except Exception as e:
        logger.error(f"Failed to load configuration: {e}")
        sys.exit(1)
    
    # --- 1. Create the system and a shutdown event ---
    system = OrderProcessingSystem(config, path_resolver=path_resolver)
    shutdown_event = asyncio.Event()
    shutdown_initiated = False

    # Get the current, running event loop
    loop = asyncio.get_running_loop()

    # --- 2. Gracefully handle shutdown signals ---
    # The 'set_event' function will be called when a signal is received
    def set_event():
        nonlocal shutdown_initiated
        if not shutdown_initiated:
            shutdown_initiated = True
            logger.info("Shutdown signal received. Initiating graceful shutdown...")
            shutdown_event.set()

    # On Windows, loop.add_signal_handler is not supported, so we use the standard signal module.
    # On Linux/macOS, we use the asyncio-native handler.
    if platform.system() == "Windows":
        # The old way is the correct way on Windows
        signal.signal(signal.SIGINT, lambda s, f: set_event())
        signal.signal(signal.SIGTERM, lambda s, f: set_event())
    else:
        # The modern, asyncio-native way for Unix-like systems
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, set_event)

    # --- 3. Use a try/finally block to guarantee cleanup ---
    try:
        logger.info("System starting... Press Ctrl+C to exit.")
        # Start the main application task
        await system.start()

        # This will pause the main function here indefinitely until the event is set
        await shutdown_event.wait()

    except Exception as e:
        logger.error(f"An unexpected error occurred in the main task: {e}")
    finally:
        # This block is GUARANTEED to run on exit or error
        logger.info("Cleaning up resources...")
        await system.stop()
        logger.info("Application has been shut down.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Application interrupted by user.")
