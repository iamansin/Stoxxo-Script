import os 
# main.py
import asyncio
import sys
import platform
from pathlib import Path
from typing import Optional
import threading

# Fix import path: ensure app root is in sys.path
_current_file = Path(__file__).resolve()
_app_root = _current_file.parent.parent.parent.parent
if str(_app_root) not in sys.path:
    sys.path.insert(0, str(_app_root))

from app.engine.core.log_listner import LogMonitor
from app.engine.core.order_processor import OrderProcessor
from app.engine.core.adapters import TradetronAdapter, AlgotestAdapter
from app.engine.core.config import Config, TradetronConfig
from app.engine.core.logging_config import setup_logging
from app.engine.core.cache_manager import VariableCache
from app.engine.core.order_book import OrderBookManager
from app.engine.core.zeromq_listener import ZeroMQListener
from app.utils.path_resolver import PathResolver

# Setup logging
setup_logging()
from loguru import logger



# Configure event loop based on platform
if platform.system() != 'Windows':
    try:
        import uvloop
        asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
        logger.info("Using uvloop event loop")
    except ImportError:
        logger.warning("uvloop not available, trying to install...")
        try:
            os.system(f"{sys.executable} -m pip install uvloop")
            import uvloop
            asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
        except Exception as e:
            logger.error(f"Failed to install uvloop: {e}")
            logger.info("Falling back to default asyncio event loop")
else:
    # Use WindowsProactorEventLoop for better performance on Windows
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    logger.info("Using Windows Proactor event loop for optimal performance")



class OrderProcessingSystem:
    """Main orchestrator for the order processing system"""

    def __init__(self, config: Config, path_resolver: Optional['PathResolver'] = None):
        self.config = config
        self.running = False
        self.cache_memory = VariableCache(config)
        self.observer: Optional[threading.Thread] = None
        self.path_resolver = path_resolver
        
        # Initialize order book with PathResolver for portable paths
        self.order_book = OrderBookManager(
            db_path=getattr(config, 'ORDER_BOOK_DB_PATH', 'database/order_book.db'),
            config=config,
            path_resolver=path_resolver
        )
        
        # Initialize components
        self.order_processor = OrderProcessor(
            max_queue_size=config.QUEUE_SIZE,
        )

        self.log_monitor = LogMonitor(
            log_path=config.LOG_PATH,
            order_processor=self.order_processor,
            trading_start=config.trading_start_time,
            trading_end=config.trading_end_time,    
            allowed_weekdays=config.allowed_weekdays,
            enable_premarket=config.enable_premarket,   
            enable_postmarket=config.enable_postmarket,
            cache_memory = self.cache_memory
        )
        
        # Initialize ZeroMQ listener
        self.zeromq_listener = ZeroMQListener(
            order_processor=self.order_processor,
            config=config
        )
        
        # Register adapters
        self._register_adapters()

    def _register_adapters(self):
        """Register trading platform adapters"""
        if self.config.ENABLE_TRADETRON:
            self.order_processor.register_adapter(
                TradetronAdapter(
                    self.config.TRADETRON_CONFIG, 
                    self.cache_memory,
                    order_book=self.order_book
                )
            )
        
        if self.config.ENABLE_ALGOTEST:
            self.order_processor.register_adapter(
                AlgotestAdapter(
                    self.config.ALGOTEST_CONFIG, 
                    self.cache_memory,
                    order_book=self.order_book
                )
            )
    
    async def start(self):
        """Start all components of the system"""
        self.running = True
        logger.info("Starting order Processing System...")
        
        # Initialize and validate order book
        try:
            logger.info("Initializing order book...")
            await self.order_book.initialize()
            logger.info("Order book initialized successfully")
        except Exception as e:
            logger.critical(f"Failed to initialize order book: {e}")
            logger.critical("Order book is not accessible. Exiting...")
            sys.exit(1)
        
        # Cleanup old positions from previous days
        try:
            logger.info("Cleaning up positions from previous days...")
            cleaned_count = await self.order_book.cleanup_old_positions_on_startup()
            if cleaned_count > 0:
                logger.info(f"Cleaned up {cleaned_count} old positions from previous days")
            else:
                logger.info("No old positions to clean up - all positions are from today")
        except Exception as e:
            logger.error(f"Failed to cleanup old positions on startup: {e}")
            logger.warning("Continuing without cleanup - manual cleanup may be required")
        
        # Start ZeroMQ listener
        try:
            logger.info("Starting ZeroMQ listener...")
            await self.zeromq_listener.start()
            logger.info("ZeroMQ listener started successfully")
        except Exception as e:
            logger.error(f"Failed to start ZeroMQ listener: {e}")
            logger.warning("Continuing without ZeroMQ support...")
        
        # Start watchdog observer (it handles its own threading)
        logger.info("Starting log monitor...")
        self.observer = self.log_monitor.start(asyncio.get_running_loop())
        logger.info("Log monitor started.")

        # Start async tasks
        logger.info("Starting processing tasks...")
        asyncio.create_task(self.order_book.scheduled_cleanup())
        await self.order_processor.start_processing()

    async def stop(self):
        """Stop all components gracefully"""
        if not self.running:
            return
            
        self.running = False
        logger.info("Stopping Order Processing System...")

        # Stop ZeroMQ listener
        try:
            logger.info("Stopping ZeroMQ listener...")
            await self.zeromq_listener.stop()
            logger.info("ZeroMQ listener stopped")
        except Exception as e:
            logger.error(f"Error stopping ZeroMQ listener: {e}")

        # Stop the log monitor thread
        self.log_monitor.stop()

        # Stop the order processor
        await self.order_processor.stop()
        
        # Close order book
        try:
            logger.info("Closing order book...")
            await self.order_book.close()
            logger.info("Order book closed")
        except Exception as e:
            logger.error(f"Error closing order book: {e}")
        
        logger.info("System stopped successfully")




