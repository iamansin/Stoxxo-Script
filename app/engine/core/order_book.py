"""
Order Book Manager for tracking positions with SQLite and async operations.

This module provides high-performance async database operations for position tracking
using SQLite with WAL mode for concurrent read/write operations.
"""

import asyncio
import aiosqlite
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from loguru import logger
import pytz
import sys
from pathlib import Path

# Fix import path
_current_file = Path(__file__).resolve()
_app_root = _current_file.parent.parent.parent.parent
if str(_app_root) not in sys.path:
    sys.path.insert(0, str(_app_root))

from app.engine.core.models import OrderObj, OrderType
from app.engine.core.config import Config

# Import PathResolver for portable path handling
try:
    from ...utils.path_resolver import PathResolver
except ImportError:
    # Fallback for when running tests or in different contexts
    PathResolver = None


class OrderBookError(Exception):
    """Base exception for order book errors"""
    pass


class DatabaseConnectionError(OrderBookError):
    """Failed to connect to database"""
    pass


class DatabaseWriteError(OrderBookError):
    """Failed to write to database"""
    pass


class DatabaseQueryError(OrderBookError):
    """Failed to query database"""
    pass


class OrderBookManager:
    """
    High-performance async SQLite manager with WAL mode for concurrent operations.
    Implements single writer, multiple readers pattern.
    
    Supports portable path resolution via PathResolver for location-independent operation.
    """
    
    def __init__(self, db_path: str, config: Config, path_resolver: Optional['PathResolver'] = None):
        """
        Initialize Order Book Manager with portable path support.
        
        Args:
            db_path: Path to SQLite database file (can be relative or absolute)
            config: System configuration object
            path_resolver: Optional PathResolver for portable path resolution.
                          If provided and db_path is relative, will resolve using PathResolver.
        """
        # Resolve database path using PathResolver if available
        if path_resolver is not None and not Path(db_path).is_absolute():
            # Extract just the filename from the path
            db_filename = Path(db_path).name
            self.db_path = path_resolver.get_database_path(db_filename)
            logger.info(f"Using PathResolver to resolve database path: {db_filename} -> {self.db_path}")
        else:
            self.db_path = Path(db_path)
        
        self.config = config
        self.path_resolver = path_resolver
        self._db_connection: Optional[aiosqlite.Connection] = None
        self._initialized = False
        self.ist_tz = pytz.timezone('Asia/Kolkata')
        
        # Retry configuration
        self.max_retries = 3
        self.retry_delays = [0.1, 0.2, 0.4]  # Exponential backoff in seconds
        
        logger.info(f"OrderBookManager initialized with database path: {self.db_path}")
    
    async def _validate_database(self) -> None:
        """
        Validate database integrity and accessibility on startup.
        
        Performs the following checks:
        - Database file is accessible and writable
        - Database is not corrupted
        - Required tables exist or can be created
        - WAL mode is properly enabled
        
        Raises:
            DatabaseConnectionError: If database validation fails
        """
        try:
            # Check if database file exists and is accessible
            if self.db_path.exists():
                # Verify file is readable and writable
                if not self.db_path.is_file():
                    raise DatabaseConnectionError(
                        f"Database path exists but is not a file: {self.db_path}"
                    )
                
                # Check if we can read the file
                try:
                    with open(self.db_path, 'rb') as f:
                        # Read first 16 bytes to verify it's a SQLite database
                        header = f.read(16)
                        if not header.startswith(b'SQLite format 3'):
                            raise DatabaseConnectionError(
                                f"File exists but is not a valid SQLite database: {self.db_path}"
                            )
                except IOError as e:
                    raise DatabaseConnectionError(
                        f"Cannot read database file: {self.db_path}. Error: {e}"
                    )
                
                logger.info(f"Database file validated: {self.db_path}")
            else:
                logger.info(f"Database file does not exist, will be created: {self.db_path}")
            
            # Verify WAL file will be in the same directory as database
            # SQLite automatically creates WAL file in same directory as database
            wal_path = self.db_path.with_suffix('.db-wal')
            logger.info(f"WAL file will be located at: {wal_path}")
            
            # Verify parent directory is writable
            if not self.db_path.parent.exists():
                logger.info(f"Creating database directory: {self.db_path.parent}")
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Test write permissions
            test_file = self.db_path.parent / '.db_write_test'
            try:
                test_file.touch()
                test_file.unlink()
                logger.info(f"Database directory is writable: {self.db_path.parent}")
            except Exception as e:
                raise DatabaseConnectionError(
                    f"Database directory is not writable: {self.db_path.parent}. Error: {e}"
                )
            
        except DatabaseConnectionError:
            raise
        except Exception as e:
            logger.error(f"Unexpected error during database validation: {e}")
            raise DatabaseConnectionError(f"Database validation failed: {e}")
    
    async def initialize(self) -> None:
        """
        Initialize database and create tables with WAL mode.
        Creates both positions_current and positions_history tables.
        
        Performs validation checks before initialization to ensure database
        is accessible and properly configured.
        """
        try:
            # Validate database before initialization
            await self._validate_database()
            
            # Ensure parent directory exists
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Connect to database
            self._db_connection = await aiosqlite.connect(str(self.db_path))
            
            # Enable WAL mode for concurrent operations
            # WAL file will automatically be created in the same directory as the database
            await self._db_connection.execute("PRAGMA journal_mode=WAL")
            await self._db_connection.execute("PRAGMA busy_timeout=5000")
            
            # Verify WAL mode is enabled
            cursor = await self._db_connection.execute("PRAGMA journal_mode")
            journal_mode = await cursor.fetchone()
            await cursor.close()
            
            if journal_mode and journal_mode[0].upper() == 'WAL':
                logger.info("WAL mode enabled successfully")
                wal_path = self.db_path.with_suffix('.db-wal')
                logger.info(f"WAL file location: {wal_path}")
            else:
                logger.warning(f"WAL mode not enabled, current mode: {journal_mode}")
            
            # Create positions_current table
            await self._db_connection.execute("""
                CREATE TABLE IF NOT EXISTS positions_current (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    strategy TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    index_name TEXT NOT NULL,
                    strike TEXT NOT NULL,
                    option_type TEXT NOT NULL,
                    expiry TEXT NOT NULL,
                    net_quantity INTEGER NOT NULL DEFAULT 0,
                    last_order_id TEXT NOT NULL,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(strategy, symbol)
                )
            """)
            
            # Create indexes for performance
            await self._db_connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_strategy_date 
                ON positions_current(strategy, last_updated)
            """)
            
            await self._db_connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_symbol 
                ON positions_current(symbol)
            """)
            
            # Create positions_history table for archival
            await self._db_connection.execute("""
                CREATE TABLE IF NOT EXISTS positions_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    strategy TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    index_name TEXT NOT NULL,
                    strike TEXT NOT NULL,
                    option_type TEXT NOT NULL,
                    expiry TEXT NOT NULL,
                    net_quantity INTEGER NOT NULL,
                    last_order_id TEXT NOT NULL,
                    archived_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    original_date DATE NOT NULL
                )
            """)
            
            await self._db_connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_history_strategy_date 
                ON positions_history(strategy, original_date)
            """)
            
            await self._db_connection.commit()
            
            self._initialized = True
            logger.info("Order Book database initialized successfully with WAL mode")
            logger.info(f"Database location: {self.db_path}")
            logger.info(f"Database is portable and location-independent")
            
        except Exception as e:
            logger.error(f"Failed to initialize Order Book database: {e}")
            raise DatabaseConnectionError(f"Database initialization failed: {e}")

    async def _execute_with_retry(
        self, 
        operation_name: str,
        query: str, 
        params: tuple = (),
        fetch: bool = False
    ) -> Any:
        """
        Execute database operation with retry logic and exponential backoff.
        
        Args:
            operation_name: Name of the operation for logging
            query: SQL query to execute
            params: Query parameters
            fetch: Whether to fetch results (for SELECT queries)
            
        Returns:
            Query results if fetch=True, None otherwise
            
        Raises:
            DatabaseWriteError: If all retry attempts fail for write operations
            DatabaseQueryError: If all retry attempts fail for read operations
        """
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                if not self._initialized or not self._db_connection:
                    raise DatabaseConnectionError("Database not initialized")
                
                cursor = await self._db_connection.execute(query, params)
                
                if fetch:
                    results = await cursor.fetchall()
                    await cursor.close()
                    return results
                else:
                    await self._db_connection.commit()
                    await cursor.close()
                    return None
                    
            except Exception as e:
                last_error = e
                logger.warning(
                    f"{operation_name} attempt {attempt + 1}/{self.max_retries} failed: {e}"
                )
                
                if attempt < self.max_retries - 1:
                    delay = self.retry_delays[attempt]
                    logger.info(f"Retrying in {delay}s...")
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        f"{operation_name} failed after {self.max_retries} attempts. "
                        f"Query: {query}, Params: {params}"
                    )
        
        # All retries exhausted
        error_class = DatabaseQueryError if fetch else DatabaseWriteError
        raise error_class(f"{operation_name} failed: {last_error}")
    
    def _standardize_symbol(self, index: str, strike: str, option_type: str, expiry: str) -> str:
        """
        Standardize symbol format to: NIFTY25450CE30NOV2025
        
        Args:
            index: Index name (e.g., NIFTY, BANKNIFTY)
            strike: Strike price (e.g., 25450)
            option_type: CE or PE
            expiry: Expiry date in YYYY-MM-DD format
            
        Returns:
            Standardized symbol string
        """
        try:
            # Parse expiry date
            expiry_date = datetime.strptime(expiry, "%Y-%m-%d")
            
            # Format: DDMMMYYYY (e.g., 30NOV2025)
            expiry_formatted = expiry_date.strftime("%d%b%Y").upper()
            
            # Combine: INDEX + STRIKE + OPTION + EXPIRY
            standardized = f"{index}{strike}{option_type}{expiry_formatted}"
            
            return standardized
            
        except Exception as e:
            logger.error(f"Error standardizing symbol: {e}")
            # Fallback to original format if standardization fails
            return f"{index}{strike}{option_type}"
    
    async def write_order(self, order: OrderObj) -> bool:
        """
        Write order to positions_current table with upsert logic.
        BUY orders: positive quantity
        SELL orders: negative quantity
        
        Args:
            order: OrderObj instance to write
            
        Returns:
            True if write successful, False otherwise
            
        Raises:
            DatabaseWriteError: If write fails after all retries
        """
        try:
            # Convert quantity based on order type
            if not isinstance(order.quantity, int):
                order.quantity = int(order.quantity)
            signed_qty = order.quantity if order.order_type == OrderType.BUY else -order.quantity
            
            # Validate net_quantity limits (±1,000,000)
            if abs(signed_qty) > 1_000_000:
                logger.error(
                    f"Order quantity exceeds limit: {signed_qty} for order {order.order_id}"
                )
                return False
            
            # Standardize symbol format
            standardized_symbol = self._standardize_symbol(
                order.index,
                order.strike,
                order.option_type.name,
                order.expiry
            )
            
            # Upsert with net_quantity calculation
            query = """
                INSERT INTO positions_current 
                    (strategy, symbol, index_name, strike, option_type, expiry, 
                     net_quantity, last_order_id, last_updated)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(strategy, symbol) DO UPDATE SET
                    net_quantity = net_quantity + ?,
                    last_order_id = ?,
                    last_updated = CURRENT_TIMESTAMP
            """
            
            params = (
                order.strategy_tag,
                standardized_symbol,
                order.index,
                order.strike,
                order.option_type.name,
                order.expiry,
                signed_qty,
                order.order_id,
                signed_qty,
                order.order_id
            )
            
            await self._execute_with_retry("write_order", query, params)
            
            logger.info(
                f"Order written to book | Order ID: {order.order_id} | "
                f"Strategy: {order.strategy_tag} | Symbol: {standardized_symbol} | "
                f"Signed Qty: {signed_qty}"
            )
            
            return True
            
        except DatabaseWriteError as e:
            logger.error(f"Failed to write order {order.order_id} to order book: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error writing order {order.order_id}: {e}")
            return False
    
    async def query_positions(
        self, 
        strategy: str, 
        date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """
        Query positions by strategy and optional date (IST timezone).
        
        Args:
            strategy: Strategy tag to filter by
            date: Optional date to filter by (IST timezone)
            
        Returns:
            List of position dictionaries
            
        Raises:
            DatabaseQueryError: If query fails after all retries
        """
        try:
            if date:
                # Convert date to IST if not already
                if date.tzinfo is None:
                    date = self.ist_tz.localize(date)
                else:
                    date = date.astimezone(self.ist_tz)
                
                # Query for specific date
                query = """
                    SELECT strategy, symbol, index_name, strike, option_type, 
                           expiry, net_quantity, last_order_id, last_updated
                    FROM positions_current
                    WHERE strategy = ? AND DATE(last_updated) = DATE(?)
                    ORDER BY last_updated DESC
                """
                params = (strategy, date.strftime('%Y-%m-%d'))
            else:
                # Query all positions for strategy
                query = """
                    SELECT strategy, symbol, index_name, strike, option_type, 
                           expiry, net_quantity, last_order_id, last_updated
                    FROM positions_current
                    WHERE strategy = ?
                    ORDER BY last_updated DESC
                """
                params = (strategy,)
            
            rows = await self._execute_with_retry(
                "query_positions", 
                query, 
                params, 
                fetch=True
            )
            
            # Convert rows to dictionaries
            positions = []
            for row in rows:
                positions.append({
                    'strategy': row[0],
                    'symbol': row[1],
                    'index': row[2],
                    'strike': row[3],
                    'option_type': row[4],
                    'expiry': row[5],
                    'net_qty': row[6],
                    'last_order_id': row[7],
                    'last_updated': row[8]
                })
            
            logger.info(
                f"Queried {len(positions)} positions for strategy {strategy}"
                + (f" on date {date.strftime('%Y-%m-%d')}" if date else "")
            )
            
            return positions
            
        except DatabaseQueryError as e:
            logger.error(f"Failed to query positions for strategy {strategy}: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error querying positions: {e}")
            return []

    async def cleanup_old_positions_on_startup(self) -> int:
        """
        Cleanup positions that are not from today on application startup.
        This prevents issues with stale positions from previous days.
        Archives old positions to history table and removes them from current.
        
        Returns:
            Number of positions cleaned up
            
        Raises:
            DatabaseWriteError: If cleanup fails after all retries
        """
        try:
            # Get today's date in IST
            today = datetime.now(self.ist_tz).date()
            today_str = today.strftime('%Y-%m-%d')
            
            logger.info(f"Starting startup cleanup for positions not from today ({today_str})...")
            
            # Start transaction
            await self._db_connection.execute("BEGIN TRANSACTION")
            
            try:
                # Copy old positions to history
                archive_query = """
                    INSERT INTO positions_history 
                        (strategy, symbol, index_name, strike, option_type, expiry,
                         net_quantity, last_order_id, archived_at, original_date)
                    SELECT strategy, symbol, index_name, strike, option_type, expiry,
                           net_quantity, last_order_id, CURRENT_TIMESTAMP, DATE(last_updated)
                    FROM positions_current
                    WHERE DATE(last_updated) != ?
                """
                
                cursor = await self._db_connection.execute(archive_query, (today_str,))
                archived_count = cursor.rowcount
                await cursor.close()
                
                # Delete archived positions from current
                delete_query = """
                    DELETE FROM positions_current
                    WHERE DATE(last_updated) != ?
                """
                
                await self._db_connection.execute(delete_query, (today_str,))
                
                # Commit transaction
                await self._db_connection.commit()
                
                logger.info(
                    f"Startup cleanup completed | Archived {archived_count} positions "
                    f"not from today ({today_str})"
                )
                
                return archived_count
                
            except Exception as e:
                # Rollback on error
                await self._db_connection.execute("ROLLBACK")
                raise e
                
        except Exception as e:
            logger.error(f"Failed to cleanup old positions on startup: {e}")
            raise DatabaseWriteError(f"Startup cleanup failed: {e}")
    
    async def cleanup_old_positions(self, days: int = 1) -> int:
        """
        Archive positions older than specified days to positions_history table.
        Uses transaction for atomic archival and deletion.
        
        Args:
            days: Number of days to retain in positions_current
            
        Returns:
            Number of positions archived
            
        Raises:
            DatabaseWriteError: If cleanup fails after all retries
        """
        try:
            cutoff_date = datetime.now(self.ist_tz) - timedelta(days=days)
            cutoff_str = cutoff_date.strftime('%Y-%m-%d')
            
            # Start transaction
            await self._db_connection.execute("BEGIN TRANSACTION")
            
            try:
                # Copy old positions to history
                archive_query = """
                    INSERT INTO positions_history 
                        (strategy, symbol, index_name, strike, option_type, expiry,
                         net_quantity, last_order_id, archived_at, original_date)
                    SELECT strategy, symbol, index_name, strike, option_type, expiry,
                           net_quantity, last_order_id, CURRENT_TIMESTAMP, DATE(last_updated)
                    FROM positions_current
                    WHERE DATE(last_updated) < ?
                """
                
                cursor = await self._db_connection.execute(archive_query, (cutoff_str,))
                archived_count = cursor.rowcount
                await cursor.close()
                
                # Delete archived positions from current
                delete_query = """
                    DELETE FROM positions_current
                    WHERE DATE(last_updated) < ?
                """
                
                await self._db_connection.execute(delete_query, (cutoff_str,))
                
                # Commit transaction
                await self._db_connection.commit()
                
                logger.info(
                    f"Cleanup completed | Archived {archived_count} positions "
                    f"older than {cutoff_str}"
                )
                
                return archived_count
                
            except Exception as e:
                # Rollback on error
                await self._db_connection.execute("ROLLBACK")
                raise e
                
        except Exception as e:
            logger.error(f"Failed to cleanup old positions: {e}")
            raise DatabaseWriteError(f"Cleanup failed: {e}")
    
    async def clear_all_positions(self) -> bool:
        """
        Clear all records from positions_current table.
        Used for manual cleanup operations.
        
        Returns:
            True if clear successful, False otherwise
            
        Raises:
            DatabaseWriteError: If clear fails after all retries
        """
        try:
            query = "DELETE FROM positions_current"
            
            await self._execute_with_retry("clear_all_positions", query)
            
            logger.warning("All positions cleared from order book")
            
            return True
            
        except DatabaseWriteError as e:
            logger.error(f"Failed to clear all positions: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error clearing positions: {e}")
            return False
    
    async def scheduled_cleanup(self) -> None:
        """
        Scheduled cleanup task that runs daily at configured time.
        Archives old positions and maintains database size.
        """
        while True:
            try:
                # Get current time in IST
                now = datetime.now(self.ist_tz)
                
                # Calculate next cleanup time (default: 00:00 IST)
                cleanup_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
                
                # If we've passed today's cleanup time, schedule for tomorrow
                if now >= cleanup_time:
                    cleanup_time += timedelta(days=1)
                
                # Calculate sleep duration
                sleep_seconds = (cleanup_time - now).total_seconds()
                
                logger.info(
                    f"Next scheduled cleanup at {cleanup_time.strftime('%Y-%m-%d %H:%M:%S IST')} "
                    f"(in {sleep_seconds/3600:.1f} hours)"
                )
                
                # Sleep until cleanup time
                await asyncio.sleep(sleep_seconds)
                
                # Perform cleanup
                logger.info("Starting scheduled cleanup...")
                archived_count = await self.cleanup_old_positions(days=1)
                logger.info(f"Scheduled cleanup completed | Archived: {archived_count} positions")
                
            except asyncio.CancelledError:
                logger.info("Scheduled cleanup task cancelled")
                break
            except Exception as e:
                logger.error(f"Error in scheduled cleanup: {e}")
                # Wait 1 hour before retrying on error
                await asyncio.sleep(3600)
    
    async def close(self) -> None:
        """
        Close database connections and cleanup resources.
        """
        try:
            if self._db_connection:
                await self._db_connection.close()
                self._db_connection = None
                self._initialized = False
                logger.info("Order Book database connection closed")
        except Exception as e:
            logger.error(f"Error closing database connection: {e}")
