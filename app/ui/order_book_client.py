"""
Order Book Client for Streamlit App.

This module provides a read-only client for the Streamlit application to query
the Order Book SQLite database. It handles async connections and provides
methods to retrieve position data.
"""

import asyncio
import aiosqlite
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import pytz
from loguru import logger

class OrderBookClient:
    """
    Async client for querying the Order Book database.
    Designed for use in the Streamlit application.
    """
    
    def __init__(self, db_path: str = "database/order_book.db"):
        """
        Initialize Order Book Client.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.ist_tz = pytz.timezone('Asia/Kolkata')
        
    async def query_positions(
        self, 
        strategy: str, 
        date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """
        Query positions by strategy and optional date.
        
        Args:
            strategy: Strategy tag to filter by
            date: Optional date to filter by (will be converted to IST)
            
        Returns:
            List of position dictionaries
        """
        if not self.db_path.exists():
            logger.warning(f"Order book database not found at {self.db_path}")
            return []
            
        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                # Enable WAL mode for concurrent reading
                await db.execute("PRAGMA journal_mode=WAL")
                
                if date:
                    # Convert date to IST if not already
                    if date.tzinfo is None:
                        date = self.ist_tz.localize(date)
                    else:
                        date = date.astimezone(self.ist_tz)
                    
                    query = """
                        SELECT strategy, symbol, index_name, strike, option_type, 
                               expiry, net_quantity, last_order_id, last_updated
                        FROM positions_current
                        WHERE strategy = ? AND DATE(last_updated) = DATE(?)
                        ORDER BY last_updated DESC
                    """
                    params = (strategy, date.strftime('%Y-%m-%d'))
                else:
                    query = """
                        SELECT strategy, symbol, index_name, strike, option_type, 
                               expiry, net_quantity, last_order_id, last_updated
                        FROM positions_current
                        WHERE strategy = ?
                        ORDER BY last_updated DESC
                    """
                    params = (strategy,)
                
                async with db.execute(query, params) as cursor:
                    rows = await cursor.fetchall()
                    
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
                    
                    return positions
                    
        except Exception as e:
            logger.error(f"Error querying order book: {e}")
            return []

    async def get_all_strategies(self) -> List[str]:
        """
        Get list of all strategies present in the order book.
        
        Returns:
            List of strategy tags
        """
        if not self.db_path.exists():
            return []
            
        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                await db.execute("PRAGMA journal_mode=WAL")
                
                query = "SELECT DISTINCT strategy FROM positions_current ORDER BY strategy"
                
                async with db.execute(query) as cursor:
                    rows = await cursor.fetchall()
                    return [row[0] for row in rows]
                    
        except Exception as e:
            logger.error(f"Error getting strategies: {e}")
            return []
