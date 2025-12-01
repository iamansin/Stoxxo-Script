# Distribution Packaging Guide

This guide explains how to create distribution packages for the Stoxxo Trading Application.

## Overview

The packaging system creates portable, self-contained distribution packages that users can extract and run on Windows, macOS, or Linux without manual setup.

## Package Contents

Each distribution package includes:

- **Application Code**: Complete `app/` directory with all Python modules
- **Configuration Files**: Sample configurations in `config/` directory
- **Launcher Scripts**: Platform-specific bootstrap scripts (`run_windows.bat`, `run_unix.sh`)
- **Dependencies**: `requirements.txt` for automatic dependency installation
- **Documentation**: Complete `README.md` with installation and usage instructions
- **Empty Directories**: Pre-created `database/`, `logs/`, and `data/` directories

## Creating Distribution Packages

### Quick Start

**Windows:**
```cmd
.\package.bat
```

**macOS/Linux:**
```bash
chmod +x package.sh
./package.sh
```

### With Custom Version

**Windows:**
```cmd
.\package.bat 1.2.3
```

**macOS/Linux:**
```bash
./package.sh 1.2.3
```

### Using Python Script Directly

```bash
python create_distribution.py [version]
```

Example:
```bash
python create_distribution.py 1.0.0
```

## Output Files

The packaging process creates:

1. **Distribution Directory**: `stoxxo-trading-app-dist/`
   - Contains the complete application structure
   - Used as the source for creating archives

2. **Unix Archive**: `stoxxo-trading-app-v{version}.tar.gz`
   - Compressed tarball for macOS and Linux
   - Preserves file permissions (executable bit on `run_unix.sh`)

3. **Windows Archive**: `stoxxo-trading-app-v{version}.zip`
   - ZIP archive for Windows systems
   - Compatible with built-in Windows extraction tools

## Package Structure

```
stoxxo-trading-app/
├── run_windows.bat              # Windows launcher
├── run_unix.sh                  # macOS/Linux launcher (executable)
├── requirements.txt             # Python dependencies
├── README.md                    # User documentation
├── app/
│   ├── __init__.py
│   ├── launcher.py              # Main entry point
│   ├── ui/                      # Streamlit UI components
│   ├── engine/                  # Backend order processing
│   └── utils/                   # Utility modules
├── config/
│   ├── config.json              # System configuration
│   ├── config.yaml              # Strategy configuration
│   ├── auth_config.json         # Authentication settings
│   └── samples/                 # Sample configurations
├── database/                    # SQLite database (empty initially)
├── logs/                        # Application logs (empty initially)
└── data/                        # User data (empty initially)
```

## Excluded Files

The following files and directories are automatically excluded from distribution packages:

- Python cache files (`__pycache__/`, `*.pyc`, `*.pyo`, `*.pyd`)
- Virtual environments (`.venv/`)
- Development files (`.git/`, `.kiro/`)
- Test artifacts (`.pytest_cache/`, `.coverage`)
- OS-specific files (`.DS_Store`, `Thumbs.db`)
- Build artifacts (`*.egg-info`)

## Verification

The packaging script automatically verifies that all required files and directories are present:

### Required Files
- `run_windows.bat`
- `run_unix.sh`
- `requirements.txt`
- `README.md`
- `app/launcher.py`
- `app/__init__.py`
- `config/config.json`

### Required Directories
- `app/`
- `app/engine/`
- `app/ui/`
- `app/utils/`
- `config/`
- `database/`
- `logs/`
- `data/`

If any required files or directories are missing, the packaging process will fail with an error message.

## Distribution Workflow

1. **Prepare Release**
   - Update version numbers in code if needed
   - Update README.md with any new features or changes
   - Test the application thoroughly

2. **Create Package**
   - Run the packaging script with the desired version number
   - Verify the output shows all files were copied successfully

3. **Test Package**
   - Extract the archive on a clean system
   - Run the launcher script to verify it works
   - Test basic functionality

4. **Distribute**
   - Upload archives to distribution platform (GitHub Releases, etc.)
   - Provide installation instructions from README.md
   - Include system requirements and troubleshooting information

## Troubleshooting

### Missing Files Warning

If you see warnings like "WARNING: file.txt not found, skipping", ensure all required files exist in the project root before packaging.

### Permission Issues (Unix)

If `run_unix.sh` is not executable after extraction:
```bash
chmod +x run_unix.sh
```

The packaging script automatically sets this permission, but some extraction tools may not preserve it.

### Archive Size

Typical package sizes:
- tar.gz: ~80-100 KB (compressed)
- zip: ~90-110 KB (compressed)

If your package is significantly larger, check for accidentally included files like:
- Virtual environment directories
- Large log files
- Database files with data

## Customization

### Adding Files to Distribution

Edit `create_distribution.py` and add files to the `files_to_copy` list:

```python
self.files_to_copy = [
    "requirements.txt",
    "run_windows.bat",
    "run_unix.sh",
    "README.md",
    "your_new_file.txt",  # Add here
]
```

### Adding Directories

Add directories to the `dirs_to_copy` list:

```python
self.dirs_to_copy = [
    "app",
    "config",
    "your_new_directory",  # Add here
]
```

### Excluding Additional Patterns

Add patterns to the `exclude_patterns` set:

```python
self.exclude_patterns = {
    "__pycache__",
    "*.pyc",
    "your_pattern",  # Add here
}
```

## Version Numbering

Follow semantic versioning (MAJOR.MINOR.PATCH):

- **MAJOR**: Incompatible API changes
- **MINOR**: New functionality (backward compatible)
- **PATCH**: Bug fixes (backward compatible)

Examples:
- `1.0.0` - Initial release
- `1.1.0` - Added new features
- `1.1.1` - Bug fixes
- `2.0.0` - Breaking changes

## Continuous Integration

To automate packaging in CI/CD pipelines:

```yaml
# Example GitHub Actions workflow
- name: Create Distribution Package
  run: |
    python create_distribution.py ${{ github.ref_name }}
    
- name: Upload Artifacts
  uses: actions/upload-artifact@v3
  with:
    name: distribution-packages
    path: |
      stoxxo-trading-app-v*.tar.gz
      stoxxo-trading-app-v*.zip
```

## Support

For issues with the packaging process:

1. Check that all required files exist in the project
2. Verify Python 3.11+ is installed
3. Ensure you have write permissions in the project directory
4. Review the error messages for specific missing files or directories

For application-specific issues, refer to the main README.md file.
