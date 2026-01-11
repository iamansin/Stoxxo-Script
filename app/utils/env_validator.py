"""
Environment Validation Utility

Provides validation methods for checking Python version, virtual environment integrity,
dependencies, and system information to ensure the application can run correctly.
"""

import sys
import platform
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import importlib.util


class EnvironmentValidator:
    """
    Environment validation utility for checking system requirements.
    
    This class provides static methods to validate the runtime environment,
    including Python version, virtual environment integrity, and dependency presence.
    """
    
    @staticmethod
    def check_python_version(min_version: Tuple[int, int] = (3, 11)) -> Tuple[bool, str]:
        """
        Check if Python version meets minimum requirement.
        
        Args:
            min_version: Tuple of (major, minor) version numbers (default: (3, 11))
        
        Returns:
            Tuple of (is_valid, message) where:
                - is_valid: True if version meets requirement, False otherwise
                - message: Human-readable message about the version check
        
        Example:
            >>> is_valid, msg = EnvironmentValidator.check_python_version((3, 11))
            >>> if not is_valid:
            ...     print(msg)
        """
        current_version = sys.version_info[:2]
        current_version_str = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        min_version_str = f"{min_version[0]}.{min_version[1]}"
        
        if current_version >= min_version:
            return True, f"Python version {current_version_str} meets requirement (>= {min_version_str})"
        else:
            return False, (
                f"Python version {current_version_str} is incompatible. "
                f"Required: Python {min_version_str} or higher. "
                f"Please upgrade your Python installation."
            )
    
    @staticmethod
    def check_venv_integrity(venv_path: Optional[Path] = None) -> Tuple[bool, str]:
        """
        Validate virtual environment is not corrupted.
        
        Checks for the presence of critical virtual environment files and directories
        to ensure the environment is properly configured and not corrupted.
        
        Args:
            venv_path: Path to the virtual environment directory (default: .venv in current dir)
        
        Returns:
            Tuple of (is_valid, message) where:
                - is_valid: True if venv is valid, False if corrupted or missing
                - message: Human-readable message about the venv status
        
        Example:
            >>> is_valid, msg = EnvironmentValidator.check_venv_integrity(Path(".venv"))
            >>> if not is_valid:
            ...     print(f"Virtual environment issue: {msg}")
        """
        if venv_path is None:
            venv_path = Path(".venv")
        
        venv_path = Path(venv_path).resolve()
        
        # Check if venv directory exists
        if not venv_path.exists():
            return False, f"Virtual environment not found at {venv_path}"
        
        if not venv_path.is_dir():
            return False, f"Virtual environment path {venv_path} is not a directory"
        
        # Check for critical files/directories based on platform
        if platform.system() == "Windows":
            python_exe = venv_path / "Scripts" / "python.exe"
            pip_exe = venv_path / "Scripts" / "pip.exe"
            activate_script = venv_path / "Scripts" / "activate.bat"
        else:
            python_exe = venv_path / "bin" / "python"
            pip_exe = venv_path / "bin" / "pip"
            activate_script = venv_path / "bin" / "activate"
        
        site_packages = venv_path / "Lib" / "site-packages" if platform.system() == "Windows" else venv_path / "lib"
        
        # Check for required files
        missing_components = []
        
        if not python_exe.exists():
            missing_components.append(f"Python executable ({python_exe.name})")
        
        if not pip_exe.exists():
            missing_components.append(f"Pip executable ({pip_exe.name})")
        
        if not activate_script.exists():
            missing_components.append(f"Activation script ({activate_script.name})")
        
        if not site_packages.exists():
            missing_components.append("site-packages directory")
        
        if missing_components:
            return False, (
                f"Virtual environment is corrupted. Missing components: {', '.join(missing_components)}. "
                f"The environment should be recreated."
            )
        
        # Verify Python executable is functional
        try:
            result = subprocess.run(
                [str(python_exe), "--version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode != 0:
                return False, f"Python executable in venv is not functional: {result.stderr}"
        except (subprocess.TimeoutExpired, FileNotFoundError, PermissionError) as e:
            return False, f"Cannot execute Python in venv: {str(e)}"
        
        return True, f"Virtual environment at {venv_path} is valid and functional"
    
    @staticmethod
    def check_dependencies(requirements_file: Optional[Path] = None) -> Tuple[bool, List[str]]:
        """
        Check for missing dependencies from requirements file.
        
        Reads the requirements.txt file and checks if each package is importable.
        Returns a list of missing packages that need to be installed.
        
        Args:
            requirements_file: Path to requirements.txt (default: requirements.txt in current dir)
        
        Returns:
            Tuple of (all_present, missing_packages) where:
                - all_present: True if all dependencies are installed, False otherwise
                - missing_packages: List of package names that are missing
        
        Example:
            >>> all_present, missing = EnvironmentValidator.check_dependencies()
            >>> if not all_present:
            ...     print(f"Missing packages: {', '.join(missing)}")
        """
        if requirements_file is None:
            requirements_file = Path("requirements.txt")
        
        requirements_file = Path(requirements_file)
        
        if not requirements_file.exists():
            return False, ["requirements.txt file not found"]
        
        # Read requirements file
        try:
            # Try UTF-8 first, then UTF-16 if that fails
            try:
                with open(requirements_file, 'r', encoding='utf-8') as f:
                    requirements = f.readlines()
            except UnicodeDecodeError:
                with open(requirements_file, 'r', encoding='utf-16') as f:
                    requirements = f.readlines()
        except Exception as e:
            return False, [f"Error reading requirements.txt: {str(e)}"]
        
        missing_packages = []
        
        for line in requirements:
            line = line.strip()
            
            # Skip empty lines and comments
            if not line or line.startswith('#'):
                continue
            
            # Skip conditional dependencies (e.g., "asyncio; python_version < '3.7'")
            # These have environment markers after semicolons
            if ';' in line:
                line = line.split(';')[0].strip()
                # If nothing left after removing condition, skip this line
                if not line:
                    continue
            
            # Extract package name (handle version specifiers)
            # Examples: "package", "package==1.0.0", "package>=1.0.0"
            package_name = line.split('==')[0].split('>=')[0].split('<=')[0].split('~=')[0].split('!=')[0].strip()
            
            # Try to import the package
            # Note: Some packages have different import names than package names
            # Common mappings
            import_name_map = {
                'pyyaml': 'yaml',
                'pyzmq': 'zmq',
                'python-dotenv': 'dotenv',
            }
            
            import_name = import_name_map.get(package_name.lower(), package_name.lower())
            
            # Check if package is importable
            spec = importlib.util.find_spec(import_name)
            if spec is None:
                # Try with the original package name if mapping didn't work
                if import_name != package_name.lower():
                    spec = importlib.util.find_spec(package_name.lower())
                
                if spec is None:
                    missing_packages.append(package_name)
        
        all_present = len(missing_packages) == 0
        return all_present, missing_packages
    
    @staticmethod
    def get_system_info() -> Dict[str, str]:
        """
        Get system information for debugging purposes.
        
        Collects information about the operating system, Python version,
        platform details, and other relevant system information.
        
        Returns:
            Dictionary containing system information with keys:
                - python_version: Full Python version string
                - python_implementation: Python implementation (CPython, PyPy, etc.)
                - platform: Platform identifier (Windows, Linux, Darwin)
                - platform_release: OS release version
                - platform_version: Detailed OS version
                - architecture: System architecture (x86_64, ARM, etc.)
                - machine: Machine type
                - processor: Processor information
        
        Example:
            >>> info = EnvironmentValidator.get_system_info()
            >>> print(f"Running on {info['platform']} with Python {info['python_version']}")
        """
        return {
            "python_version": sys.version,
            "python_implementation": platform.python_implementation(),
            "python_version_tuple": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "platform": platform.system(),
            "platform_release": platform.release(),
            "platform_version": platform.version(),
            "architecture": platform.machine(),
            "machine": platform.machine(),
            "processor": platform.processor() or "Unknown",
            "python_executable": sys.executable,
        }
