"""
Path Resolution Utility

Provides centralized path resolution for all components to ensure portability
and location independence across different operating systems and installation locations.
"""

from pathlib import Path
from typing import Optional


class PathResolver:
    """
    Centralized path resolution utility for portable application paths.
    
    This class provides methods to resolve paths relative to the application root,
    ensuring the application works regardless of installation location or platform.
    
    Attributes:
        app_root: The root directory of the application
        config_dir: Directory containing configuration files
        database_dir: Directory containing database files
        logs_dir: Directory containing log files
        data_dir: Directory containing user data files
    """
    
    def __init__(self, app_root: Path):
        """
        Initialize PathResolver with application root directory.
        
        Args:
            app_root: Path object representing the application root directory
        """
        self.app_root = Path(app_root).resolve()
        self.config_dir = self.app_root / "config"
        self.database_dir = self.app_root / "database"
        self.logs_dir = self.app_root / "logs"
        self.data_dir = self.app_root / "data"
    
    def get_config_path(self, filename: str) -> Path:
        """
        Resolve configuration file path relative to config directory.
        
        Args:
            filename: Name of the configuration file (e.g., "config.json")
        
        Returns:
            Absolute Path object to the configuration file
        
        Example:
            >>> resolver = PathResolver(Path("/app"))
            >>> resolver.get_config_path("config.json")
            Path("/app/config/config.json")
        """
        return self.config_dir / filename
    
    def get_database_path(self, filename: str) -> Path:
        """
        Resolve database file path relative to database directory.
        
        Args:
            filename: Name of the database file (e.g., "order_book.db")
        
        Returns:
            Absolute Path object to the database file
        
        Example:
            >>> resolver = PathResolver(Path("/app"))
            >>> resolver.get_database_path("order_book.db")
            Path("/app/database/order_book.db")
        """
        return self.database_dir / filename
    
    def get_log_path(self, subdir: Optional[str] = None) -> Path:
        """
        Resolve log directory path, optionally with subdirectory.
        
        Args:
            subdir: Optional subdirectory name within logs directory
        
        Returns:
            Absolute Path object to the log directory or subdirectory
        
        Example:
            >>> resolver = PathResolver(Path("/app"))
            >>> resolver.get_log_path()
            Path("/app/logs")
            >>> resolver.get_log_path("2025-12-01")
            Path("/app/logs/2025-12-01")
        """
        if subdir:
            return self.logs_dir / subdir
        return self.logs_dir
    
    def ensure_path_exists(self, path: Path, is_dir: bool = True) -> Path:
        """
        Ensure a path exists, creating it if necessary.
        
        Args:
            path: Path object to check and create if needed
            is_dir: If True, create as directory; if False, create parent directory
        
        Returns:
            The same Path object (for chaining)
        
        Raises:
            OSError: If path creation fails due to permissions or other issues
        
        Example:
            >>> resolver = PathResolver(Path("/app"))
            >>> resolver.ensure_path_exists(resolver.logs_dir)
            Path("/app/logs")
        """
        if is_dir:
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
        
        return path
