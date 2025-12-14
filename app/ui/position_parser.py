"""
CSV parsing utilities for Stoxxo position files.

This module provides functions to parse Stoxxo position CSV files,
extract symbol components, and calculate position differences for synchronization.
"""

import pandas as pd
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from loguru import logger
import sys
from pathlib import Path

# Fix import path
_current_file = Path(__file__).resolve()
_app_root = _current_file.parent.parent.parent
if str(_app_root) not in sys.path:
    sys.path.insert(0, str(_app_root))

from app.ui.symbol_parser import SymbolParser


# parse_expiry_date and parse_symbol functions removed - using SymbolParser instead

def _standardize_symbol(index: str, strike: str, option_type: str, expiry: str) -> str:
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


def parse_stoxxo_csv(file_path_or_buffer, config_path: str = "config/config.yaml") -> Tuple[List[Dict[str, any]], List[str]]:
    """
    Parse Stoxxo position CSV file with robust symbol parsing.
    
    Supports multiple symbol formats:
    - Compact: "NIFTY24000CE28NOV25"
    - Spaced: "NIFTY 04NOV2025 PE 24100"
    - Monthly: "BANKNIFTY OCT 52000 CE"
    
    Expected CSV columns: Symbol, Net Qty, UserID
    
    Args:
        file_path_or_buffer: File path string or file-like object (e.g., from Streamlit uploader)
        config_path: Path to config.yaml for monthly expiry mappings
        
    Returns:
        Tuple of (positions_list, errors_list)
        - positions: List of dictionaries with keys: strategy, symbol, index, strike, 
                     option_type, expiry, net_qty, row_number
        - errors: List of error messages for rows that failed to parse
        
    Raises:
        ValueError: If CSV format is invalid or required columns are missing
    """
    try:
        # Initialize symbol parser
        parser = SymbolParser(config_path)
        
        # Read CSV file
        df = pd.read_csv(file_path_or_buffer)
        logger.info(f"CSV loaded: {df.shape[0]} rows, {df.shape[1]} columns")
        
        # Validate required columns
        required_columns = ['Symbol', 'Net Qty', 'UserID']
        missing_columns = [col for col in required_columns if col not in df.columns]
        
        if missing_columns:
            error_msg = f"Missing required columns: {', '.join(missing_columns)}"
            logger.error(f"{error_msg}. Found: {list(df.columns)}")
            raise ValueError(error_msg)
        
        positions = []
        errors = []
        
        # Process each row
        for idx, row in df.iterrows():
            row_number = idx + 2  # +2 because: +1 for 0-index, +1 for header row
            
            try:
                # Parse symbol components using robust parser
                symbol_str = str(row['Symbol']).strip()
                parsed = parser.parse_symbol(symbol_str)
                
                # Standardize symbol format for consistency
                standardized_symbol = _standardize_symbol(
                    parsed['index'],
                    parsed['strike'],
                    parsed['option_type'],
                    parsed['expiry']
                )
                
                # Extract net quantity
                net_qty = int(row['Net Qty'])
                
                # Extract strategy (UserID)
                strategy = str(row['UserID']).strip()
                
                if not strategy:
                    raise ValueError("UserID (strategy) is empty")
                
                # Build position record with standardized symbol
                position = {
                    'strategy': strategy,
                    'symbol': standardized_symbol,
                    'index': parsed['index'],
                    'strike': parsed['strike'],
                    'option_type': parsed['option_type'],
                    'expiry': parsed['expiry'],
                    'net_qty': net_qty,
                    'row_number': row_number
                }
                
                positions.append(position)
                
            except Exception as e:
                error_msg = f"Row {row_number}: {str(e)}"
                errors.append(error_msg)
                logger.warning(f"Row {row_number} parse error: {e}")
                continue
        
        if errors:
            logger.warning(f"Parsed with {len(errors)} errors")
        
        logger.info(f"Successfully parsed {len(positions)} positions")
        
        return positions, errors
        
    except pd.errors.EmptyDataError as e:
        logger.error(f"CSV file is empty: {e}")
        raise ValueError("CSV file is empty")
    except pd.errors.ParserError as e:
        logger.error(f"CSV parsing error: {e}")
        raise ValueError(f"Invalid CSV format: {e}")
    except Exception as e:
        logger.error(f"Error reading CSV file: {e}")
        raise ValueError(f"Failed to read CSV file: {e}")


def calculate_differences(
    stoxxo_positions: List[Dict[str, any]],
    orderbook_positions: List[Dict[str, any]]
) -> List[Dict[str, any]]:
    """
    Calculate position differences between Stoxxo and Order Book.
    Uses standardized symbol format for matching.
    
    Args:
        stoxxo_positions: List of positions from Stoxxo CSV
        orderbook_positions: List of positions from Order Book
        
    Returns:
        List of difference records with keys:
        - All fields from stoxxo_positions
        - orderbook_qty: Quantity in order book
        - difference: stoxxo_net_qty - orderbook_net_qty
        - order_type: "BUY" if difference > 0, "SELL" if difference < 0
        - quantity: Absolute value of difference
    """
    try:
        # Create lookup dictionary for order book positions
        # Use both symbol-based and component-based keys for flexibility
        ob_lookup_by_symbol = {}
        ob_lookup_by_components = {}
        
        if not orderbook_positions:
            raise ValueError("There are no positions in orderbook")
        
        for pos in orderbook_positions:
            # Symbol-based key (standardized format)
            symbol_key = pos.get('symbol', '')
            if symbol_key:
                ob_lookup_by_symbol[f"{pos['strategy']}_{symbol_key}"] = pos.get('net_qty', 0)
            
            # Component-based key (fallback)
            component_key = f"{pos['strategy']}_{pos['index']}_{pos['strike']}_{pos['option_type']}_{pos['expiry']}"
            ob_lookup_by_components[component_key] = pos.get('net_qty', 0)
        
        differences = []
        
        # Calculate differences for each Stoxxo position
        for stoxxo_pos in stoxxo_positions:
            # Try symbol-based lookup first (more reliable)
            symbol_key = f"{stoxxo_pos['strategy']}_{stoxxo_pos['symbol']}"
            ob_qty = ob_lookup_by_symbol.get(symbol_key)
            
            # Fallback to component-based lookup
            if ob_qty is None:
                component_key = f"{stoxxo_pos['strategy']}_{stoxxo_pos['index']}_{stoxxo_pos['strike']}_{stoxxo_pos['option_type']}_{stoxxo_pos['expiry']}"
                ob_qty = ob_lookup_by_components.get(component_key, 0)
            
            # Calculate difference
            diff = stoxxo_pos['net_qty'] - ob_qty
            
            # Only include positions with differences
            if diff != 0:
                difference_record = {
                    **stoxxo_pos,  # Include all original fields
                    'orderbook_qty': ob_qty,
                    'difference': diff,
                    'order_type': 'BUY' if diff > 0 else 'SELL',
                    'quantity': abs(diff)
                }
                differences.append(difference_record)
        
        logger.info(f"Found {len(differences)} position discrepancies out of {len(stoxxo_positions)} positions")
        
        return differences
        
    except Exception as e:
        logger.error(f"Error calculating differences: {e}")
        raise ValueError(f"Failed to calculate position differences: {e}")
