#!/usr/bin/env python3
"""
Distribution Package Creator for Stoxxo Trading Application

This script creates portable distribution packages for Windows and Unix platforms.
It handles:
- Creating distribution directory structure
- Copying application files
- Creating empty directories
- Setting executable permissions
- Creating tar.gz and zip archives
"""

import os
import shutil
import stat
import tarfile
import zipfile
from pathlib import Path
from typing import List, Set
import sys


class DistributionPackager:
    """Creates distribution packages for the Stoxxo Trading Application"""
    
    def __init__(self, version: str = "1.0.0"):
        self.version = version
        self.root_dir = Path(__file__).resolve().parent
        self.dist_name = "stoxxo-trading-app"
        self.dist_dir = self.root_dir / f"{self.dist_name}-dist"
        self.archive_base_name = f"{self.dist_name}-v{self.version}"
        
        # Files and directories to include
        self.files_to_copy = [
            "requirements.txt",
            "install.bat",
            "run_windows.bat",
            "run_unix.sh",
            "README.md",
        ]
        
        self.dirs_to_copy = [
            "app",
            "config",
        ]
        
        # Empty directories to create
        self.empty_dirs = [
            "database",
            "logs",
            "data",
        ]
        
        # Patterns to exclude
        self.exclude_patterns = {
            "__pycache__",
            "*.pyc",
            "*.pyo",
            "*.pyd",
            ".pytest_cache",
            ".coverage",
            "*.egg-info",
            ".DS_Store",
            "Thumbs.db",
        }
    
    def should_exclude(self, path: Path) -> bool:
        """Check if a path should be excluded from the distribution"""
        path_str = str(path)
        for pattern in self.exclude_patterns:
            if pattern.startswith("*"):
                if path.name.endswith(pattern[1:]):
                    return True
            elif pattern in path.parts:
                return True
        return False
    
    def clean_dist_directory(self):
        """Remove existing distribution directory if it exists"""
        if self.dist_dir.exists():
            print(f"Removing existing distribution directory: {self.dist_dir}")
            shutil.rmtree(self.dist_dir)
    
    def create_dist_directory(self):
        """Create the distribution directory structure"""
        print(f"Creating distribution directory: {self.dist_dir}")
        self.dist_dir.mkdir(parents=True, exist_ok=True)
    
    def copy_files(self):
        """Copy individual files to distribution directory"""
        print("\nCopying files...")
        for file_name in self.files_to_copy:
            src = self.root_dir / file_name
            dst = self.dist_dir / file_name
            
            if not src.exists():
                print(f"  WARNING: {file_name} not found, skipping")
                continue
            
            print(f"  Copying {file_name}")
            shutil.copy2(src, dst)
    
    def copy_directories(self):
        """Copy directories to distribution directory"""
        print("\nCopying directories...")
        for dir_name in self.dirs_to_copy:
            src = self.root_dir / dir_name
            dst = self.dist_dir / dir_name
            
            if not src.exists():
                print(f"  WARNING: {dir_name} not found, skipping")
                continue
            
            print(f"  Copying {dir_name}/")
            self._copy_tree_filtered(src, dst)
    
    def _copy_tree_filtered(self, src: Path, dst: Path):
        """Copy directory tree with filtering"""
        dst.mkdir(parents=True, exist_ok=True)
        
        for item in src.iterdir():
            src_item = src / item.name
            dst_item = dst / item.name
            
            if self.should_exclude(src_item):
                continue
            
            if src_item.is_dir():
                self._copy_tree_filtered(src_item, dst_item)
            else:
                shutil.copy2(src_item, dst_item)
    
    def create_empty_directories(self):
        """Create empty directories in distribution"""
        print("\nCreating empty directories...")
        for dir_name in self.empty_dirs:
            dir_path = self.dist_dir / dir_name
            print(f"  Creating {dir_name}/")
            dir_path.mkdir(parents=True, exist_ok=True)
            
            # Create .gitkeep file to preserve directory in version control
            gitkeep = dir_path / ".gitkeep"
            gitkeep.touch()
    
    def set_executable_permissions(self):
        """Set executable permissions on Unix launcher script"""
        print("\nSetting executable permissions...")
        unix_launcher = self.dist_dir / "run_unix.sh"
        
        if unix_launcher.exists():
            print(f"  Setting executable permission on run_unix.sh")
            # Add execute permission for owner, group, and others
            current_permissions = unix_launcher.stat().st_mode
            unix_launcher.chmod(current_permissions | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        else:
            print(f"  WARNING: run_unix.sh not found")
    
    def create_tar_archive(self) -> Path:
        """Create tar.gz archive for Unix systems"""
        archive_name = f"{self.archive_base_name}.tar.gz"
        archive_path = self.root_dir / archive_name
        
        print(f"\nCreating tar.gz archive: {archive_name}")
        
        with tarfile.open(archive_path, "w:gz") as tar:
            tar.add(self.dist_dir, arcname=self.dist_name)
        
        size_mb = archive_path.stat().st_size / (1024 * 1024)
        print(f"  Created {archive_name} ({size_mb:.2f} MB)")
        
        return archive_path
    
    def create_zip_archive(self) -> Path:
        """Create zip archive for Windows systems"""
        archive_name = f"{self.archive_base_name}.zip"
        archive_path = self.root_dir / archive_name
        
        print(f"\nCreating zip archive: {archive_name}")
        
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            for root, dirs, files in os.walk(self.dist_dir):
                # Filter out excluded directories
                dirs[:] = [d for d in dirs if not self.should_exclude(Path(root) / d)]
                
                for file in files:
                    file_path = Path(root) / file
                    if self.should_exclude(file_path):
                        continue
                    
                    arcname = self.dist_name / file_path.relative_to(self.dist_dir)
                    zipf.write(file_path, arcname)
        
        size_mb = archive_path.stat().st_size / (1024 * 1024)
        print(f"  Created {archive_name} ({size_mb:.2f} MB)")
        
        return archive_path
    
    def verify_distribution(self) -> bool:
        """Verify that the distribution contains all required files"""
        print("\nVerifying distribution...")
        
        required_files = [
            "run_windows.bat",
            "run_unix.sh",
            "requirements.txt",
            "README.md",
            "app/launcher.py",
            "app/__init__.py",
            "config/config.json",
        ]
        
        required_dirs = [
            "app",
            "app/engine",
            "app/ui",
            "app/utils",
            "config",
            "database",
            "logs",
            "data",
        ]
        
        all_valid = True
        
        # Check files
        for file_path in required_files:
            full_path = self.dist_dir / file_path
            if not full_path.exists():
                print(f"  ERROR: Missing required file: {file_path}")
                all_valid = False
            else:
                print(f"  ✓ {file_path}")
        
        # Check directories
        for dir_path in required_dirs:
            full_path = self.dist_dir / dir_path
            if not full_path.is_dir():
                print(f"  ERROR: Missing required directory: {dir_path}")
                all_valid = False
            else:
                print(f"  ✓ {dir_path}/")
        
        return all_valid
    
    def create_distribution(self):
        """Main method to create the distribution package"""
        print("=" * 70)
        print(f"Creating Stoxxo Trading Application Distribution v{self.version}")
        print("=" * 70)
        
        try:
            # Step 1: Clean and create distribution directory
            self.clean_dist_directory()
            self.create_dist_directory()
            
            # Step 2: Copy files and directories
            self.copy_files()
            self.copy_directories()
            
            # Step 3: Create empty directories
            self.create_empty_directories()
            
            # Step 4: Set executable permissions
            self.set_executable_permissions()
            
            # Step 5: Verify distribution
            if not self.verify_distribution():
                print("\n❌ Distribution verification failed!")
                return False
            
            # Step 6: Create archives
            tar_path = self.create_tar_archive()
            zip_path = self.create_zip_archive()
            
            print("\n" + "=" * 70)
            print("✓ Distribution packages created successfully!")
            print("=" * 70)
            print(f"\nDistribution directory: {self.dist_dir}")
            print(f"Unix archive:          {tar_path}")
            print(f"Windows archive:       {zip_path}")
            print("\nYou can now distribute these archives to users.")
            
            return True
            
        except Exception as e:
            print(f"\n❌ Error creating distribution: {e}")
            import traceback
            traceback.print_exc()
            return False


def main():
    """Main entry point"""
    # Parse version from command line if provided
    version = "1.0.0"
    if len(sys.argv) > 1:
        version = sys.argv[1]
    
    packager = DistributionPackager(version=version)
    success = packager.create_distribution()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
