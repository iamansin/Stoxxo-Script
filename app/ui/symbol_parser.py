"""
Symbol Parser Module

Provides robust symbol parsing functionality for various expiry formats.
Supports:
- Compact format: "NIFTY24000CE28NOV25"
- Spaced format: "NIFTY 04NOV2025 PE 24100"
- Monthly expiry: "BANKNIFTY OCT 52000 CE"
- Day format: "NIFTY 7TH OCT 24000 CE"

Reuses logic from log_listner.py for consistency across the application.
"""

import re
import yaml
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional
from pathlib import Path
from loguru import logger

try:
    from Order_Processor.core.models import OptionType
except ImportError:
    # Fallback for when running outside Order_Processor context
    class OptionType:
        CE = "CE"
        PE = "PE"


class SymbolParser:
    """
    Parses trading symbols with multiple expiry format support.
    Handles monthly expiry mappings from config.yaml.
    """
    
    def __init__(self, config_path: str = "config/config.yaml"):
        """
        Initialize symbol parser with config.
        
        Args:
            config_path: Path to config.yaml file
        """
        self.config_path = Path(config_path)
        self.monthly_expiry = self._load_monthly_expiry()
        
    def _load_monthly_expiry(self) -> Dict[str, Dict[str, str]]:
        """
        Load monthly expiry mappings from config.yaml.
        
        Returns:
            Dictionary with structure: {index: {month: expiry_date}}
        """
        try:
            if not self.config_path.exists():
                logger.warning(f"Config file not found at {self.config_path}, using empty monthly expiry")
                return {}
                
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)
                
            monthly_expiry = config.get('monthly_expiry', {})
            logger.info(f"Loaded monthly expiry for {len(monthly_expiry)} indices")
            return monthly_expiry
            
        except Exception as e:
            logger.error(f"Error loading config: {e}")
            return {}
    
    def _format_expiry(self, expiry_str: str, index: str) -> str:
        """
        Parses expiry strings into YYYY-MM-DD format.

        Supports:
        - '7TH OCT'
        - '05 NOV'
        - '16OCT25'
        - '04NOV2025'
        - 'OCT'
        - 'DEC'
        - 'OCT25' (same as 'OCT')
        
        Args:
            expiry_str: Expiry string in various formats
            index: Index name (needed for monthly expiry lookup)
            
        Returns:
            Expiry date in YYYY-MM-DD format
        """
        expiry_str = expiry_str.strip().upper()
        today = datetime.today()
        current_year = today.year
        current_month = today.month

        # --- 1. Handle compact format: 16OCT25 or 04NOV2025 ---
        try:
            # Format: DDMMMYY (e.g., 16OCT25)
            if len(expiry_str) == 7 and expiry_str[:2].isdigit():
                day = int(expiry_str[:2])
                month_str = expiry_str[2:5]
                year = int("20" + expiry_str[5:])
                month = datetime.strptime(month_str, "%b").month
                return datetime(year, month, day).strftime("%Y-%m-%d")
            
            # Format: DDMMMYYYY (e.g., 04NOV2025)
            if len(expiry_str) == 9 and expiry_str[:2].isdigit():
                day = int(expiry_str[:2])
                month_str = expiry_str[2:5]
                year = int(expiry_str[5:9])
                month = datetime.strptime(month_str, "%b").month
                return datetime(year, month, day).strftime("%Y-%m-%d")
        except Exception:
            pass

        parts = expiry_str.split()

        # --- 1.b Handle compact day+month without spaces: '25OCT' ---
        try:
            if re.match(r'^\d{1,2}[A-Z]{3}$', expiry_str):
                # e.g. '25OCT' -> day=25, month=OCT, year=current_year
                day = int(expiry_str[:-3])
                month_str = expiry_str[-3:]
                month = datetime.strptime(month_str, "%b").month
                year = current_year
                return datetime(year, month, day).strftime("%Y-%m-%d")
        except Exception:
            pass

        # --- 2. Handle Day + Month + (optional year): '7TH OCT', '05 NOV' ---
        if len(parts) >= 2:
            try:
                day_str = parts[0].rstrip("STNDRDTH")  # Remove suffix like 7TH → 7
                day = int(day_str)
                month = datetime.strptime(parts[1], "%b").month
                year = current_year
                if len(parts) == 3 and parts[2].isdigit():
                    year_str = parts[2]
                    year = int("20" + year_str) if len(year_str) == 2 else int(year_str)
                return datetime(year, month, day).strftime("%Y-%m-%d")
            except Exception:
                pass

        # --- 3. Handle Month-only: 'OCT', 'OCT25', 'DEC' ---
        try:
            # Remove year from 'OCT25' to treat like 'OCT'
            if len(expiry_str) > 3 and expiry_str[:3].isalpha():
                month_str = expiry_str[:3]
            else:
                month_str = expiry_str

            # Look up monthly expiry from config
            if index in self.monthly_expiry and month_str in self.monthly_expiry[index]:
                expiry_date = self.monthly_expiry[index][month_str]
                # Format: YY-MM-DD, convert to YYYY-MM-DD
                parts = expiry_date.split('-')
                if len(parts) == 3:
                    year = int("20" + parts[0])
                    month = int(parts[1])
                    day = int(parts[2])
                    return datetime(year, month, day).strftime("%Y-%m-%d")
            else:
                logger.warning(f"No monthly expiry found for {index} {month_str}")
                raise ValueError(f"Monthly expiry not configured for {index} {month_str}")
            
        except Exception:
            raise ValueError(f"Unrecognized expiry format: '{expiry_str}'")

    def parse_symbol(self, symbol_str: str) -> Dict[str, str]:
        """
        Parse symbol with flexible format support.
        
        Formats supported:
        1. Compact: "NIFTY24000CE28NOV25"
        2. Spaced: "NIFTY 04NOV2025 PE 24100"
        3. Spaced with day: "NIFTY 7TH OCT 24000 CE"
        4. Monthly: "BANKNIFTY OCT 52000 CE"
        
        Args:
            symbol_str: Symbol string to parse
            
        Returns:
            Dictionary with keys: index, strike, option_type, expiry
        """
        symbol_str = symbol_str.strip().upper()
        
        # Try compact format first: NIFTY24000CE28NOV25 or SENSEX25OCT85700CE
        result = self._try_compact_format(symbol_str)
        if result:
            return result
        
        # Try spaced format: "NIFTY 04NOV2025 PE 24100" or "NIFTY OCT 52000 CE"
        result = self._try_spaced_format(symbol_str)
        if result:
            return result
        
        raise ValueError(f"Unable to parse symbol: {symbol_str}")
    
    def _try_compact_format(self, symbol_str: str) -> Optional[Dict[str, str]]:
        """
        Try parsing compact format: NIFTY24000CE28NOV25
        
        Returns:
            Parsed dict or None if format doesn't match
        """
        try:
            # Try several compact patterns to handle variants seen in CSVs.
            # Pattern A: INDEX + STRIKE + OPTION + EXPIRY (e.g., NIFTY24000CE28NOV25)
            m = re.match(r'^(?P<index>[A-Z]+)(?P<strike>\d+)(?P<option>CE|PE)(?P<expiry>\d{1,2}[A-Z]{3}\d{2,4})$', symbol_str)
            if m:
                index = m.group('index')
                strike = m.group('strike')
                option_type = m.group('option')
                expiry_raw = m.group('expiry')
                expiry = self._format_expiry(expiry_raw, index)
                return {
                    'index': index,
                    'strike': strike,
                    'option_type': option_type,
                    'expiry': expiry
                }


            # Pattern B1: INDEX + EXPIRY(DAY+MONTH) + STRIKE + OPTION (e.g., SENSEX25OCT85700CE)
            m = re.match(r'^(?P<index>[A-Z]+)(?P<expiry>\d{1,2}[A-Z]{3})(?P<strike>\d+)(?P<option>CE|PE)$', symbol_str)
            if m:
                index = m.group('index')
                strike = m.group('strike')
                option_type = m.group('option')
                expiry_raw = m.group('expiry')
                expiry = self._format_expiry(expiry_raw, index)
                return {
                    'index': index,
                    'strike': strike,
                    'option_type': option_type,
                    'expiry': expiry
                }

            # Pattern B2: INDEX + EXPIRY(DAY+MONTH+YEAR) + STRIKE + OPTION (e.g., SENSEX25OCT2025 85700 CE)
            # Require strike to be at least 3 digits to avoid greedy year capture
            m = re.match(r'^(?P<index>[A-Z]+)(?P<expiry>\d{1,2}[A-Z]{3}\d{2,4})(?P<strike>\d{3,})(?P<option>CE|PE)$', symbol_str)
            if m:
                index = m.group('index')
                strike = m.group('strike')
                option_type = m.group('option')
                expiry_raw = m.group('expiry')
                expiry = self._format_expiry(expiry_raw, index)
                return {
                    'index': index,
                    'strike': strike,
                    'option_type': option_type,
                    'expiry': expiry
                }

            # Pattern C: INDEX + EXPIRY + OPTION + STRIKE (e.g., SENSEX25OCTCE85700) - less common
            m = re.match(r'^(?P<index>[A-Z]+)(?P<expiry>\d{1,2}[A-Z]{3}\d{2,4})(?P<option>CE|PE)(?P<strike>\d+)$', symbol_str)
            if m:
                index = m.group('index')
                strike = m.group('strike')
                option_type = m.group('option')
                expiry_raw = m.group('expiry')
                expiry = self._format_expiry(expiry_raw, index)
                return {
                    'index': index,
                    'strike': strike,
                    'option_type': option_type,
                    'expiry': expiry
                }

            # If none matched, return None
            return None

        except Exception as e:
            logger.debug(f"Compact format parsing failed: {e}")
            return None
    
    def _try_spaced_format(self, symbol_str: str) -> Optional[Dict[str, str]]:
        """
        Try parsing spaced format using regex.
        
        Supports:
        - "NIFTY 04NOV2025 PE 24100"
        - "NIFTY 7TH OCT 24000 CE"
        - "BANKNIFTY OCT 52000 CE"
        
        Returns:
            Parsed dict or None if format doesn't match
        """
        pattern = r"""
            ^\s*
            (?P<index>[A-Z]+)                        # Index
            \s+
            (?:
                (?P<day1>\d{1,2}(?:ST|ND|RD|TH)?)     # Day with suffix (7TH)
                \s+
                (?P<month1>[A-Z]{3})                  # Month (OCT)
                (?:\s*(?P<year1>\d{2,4}))?            # Optional year
                |
                (?P<compact>\d{1,2}[A-Z]{3}\d{2,4})   # Compact expiry e.g., 16OCT25 or 04NOV2025
                |
                (?P<month2>[A-Z]{3})(?P<year2>\d{2,4})? # Month or Month+Year e.g., OCT, OCT25
            )
            \s+
            (?:(?P<strike>\d+)\s+(?P<option_type>CE|PE|C|P)   # Strike then Option
             |(?P<option_type2>CE|PE|C|P)\s+(?P<strike2>\d+))  # Option then Strike
            \s*$
        """

        match = re.match(pattern, symbol_str, re.IGNORECASE | re.VERBOSE)
        if not match:
            return None

        index = match.group("index").upper()

        # Determine which expiry format matched
        if match.group("compact"):
            expiry_raw = match.group("compact").upper()
        elif match.group("day1") and match.group("month1"):
            expiry_raw = f"{match.group('day1').upper()} {match.group('month1').upper()}"
            if match.group("year1"):
                expiry_raw += " " + match.group("year1")
        elif match.group("month2"):
            expiry_raw = match.group("month2").upper()
            if match.group("year2"):
                expiry_raw += match.group("year2")
        else:
            return None

        expiry = self._format_expiry(expiry_raw, index)
        # Determine strike and option from whichever alternative matched
        if match.group('strike') and match.group('option_type'):
            strike = match.group('strike')
            opt_raw = match.group('option_type').upper()
        else:
            strike = match.group('strike2')
            opt_raw = match.group('option_type2').upper()

        option_type = 'CE' if opt_raw in ("CE", "C") else 'PE'
        
        return {
            'index': index,
            'strike': strike,
            'option_type': option_type,
            'expiry': expiry
        }


# Convenience function for direct usage
def parse_symbol(symbol_str: str, config_path: str = "config/config.yaml") -> Dict[str, str]:
    """
    Parse a trading symbol string.
    
    Args:
        symbol_str: Symbol to parse
        config_path: Path to config.yaml
        
    Returns:
        Dictionary with index, strike, option_type, expiry
    """
    parser = SymbolParser(config_path)
    return parser.parse_symbol(symbol_str)
