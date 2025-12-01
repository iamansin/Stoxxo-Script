# Requirements Document

## Introduction

This specification defines the requirements for transforming the Stoxxo Order Processing System into a fully portable, self-contained distribution package. The system currently consists of a backend order processing engine, a Streamlit-based configuration UI, and various supporting components (SQLite database, configuration files, adapters). The goal is to enable users to run the complete application on any Windows, macOS, or Linux system by simply extracting a package and running a launcher script, without requiring manual dependency installation or path configuration.

## Glossary

- **Order Processing Engine**: The async Python backend (`Order_Processor/app.py`) that monitors CSV files and routes trading orders to platforms
- **Streamlit UI**: The web-based configuration manager (`config_manager.py`) that provides user interface for system control and configuration
- **Virtual Environment**: An isolated Python environment (`.venv`) containing all required dependencies
- **Launcher Script**: Platform-specific scripts (`run_windows.bat`, `run_unix.sh`) that bootstrap the application
- **Configuration Files**: JSON and YAML files that control system behavior and trading strategies
- **Order Book Database**: SQLite database (`order_book.db`) with write-ahead log (`.db-wal`) for tracking positions
- **Portable Path**: A relative file path that works regardless of installation location
- **Distribution Package**: The complete, self-contained application bundle ready for deployment

## Requirements

### Requirement 1

**User Story:** As a user, I want to run the trading application on any system without manual setup, so that I can deploy quickly without technical expertise.

#### Acceptance Criteria

1. WHEN a user extracts the distribution package THEN the system SHALL contain all necessary files in a self-contained directory structure
2. WHEN a user runs the launcher script THEN the system SHALL automatically create a virtual environment if one does not exist
3. WHEN the virtual environment is created THEN the system SHALL install all dependencies from requirements.txt without user intervention
4. WHEN dependencies are already installed THEN the system SHALL skip reinstallation to improve startup time
5. WHEN the launcher detects a corrupted virtual environment THEN the system SHALL recreate it automatically

### Requirement 2

**User Story:** As a user, I want the application to work on Windows, macOS, and Linux, so that I can deploy on my preferred operating system.

#### Acceptance Criteria

1. WHEN a user runs the Windows launcher THEN the system SHALL execute using Windows-specific commands and path separators
2. WHEN a user runs the Unix launcher THEN the system SHALL execute using POSIX-compliant shell commands
3. WHEN the launcher detects the Python executable THEN the system SHALL use `python` on Windows and `python3` on Unix systems
4. WHEN the application accesses file paths THEN the system SHALL use platform-independent path handling via `pathlib.Path`
5. WHEN the launcher script is executed on Unix THEN the system SHALL have executable permissions set correctly

### Requirement 3

**User Story:** As a user, I want all file paths to work regardless of installation location, so that I can place the application anywhere on my filesystem.

#### Acceptance Criteria

1. WHEN the application references configuration files THEN the system SHALL use paths relative to the application root directory
2. WHEN the application accesses the database THEN the system SHALL construct the path using `Path(__file__).resolve().parent`
3. WHEN the application loads strategies THEN the system SHALL resolve YAML paths relative to the configuration file location
4. WHEN the application creates log directories THEN the system SHALL create them relative to the application root if they do not exist
5. WHEN the user moves the application directory THEN the system SHALL continue functioning without configuration changes

### Requirement 4

**User Story:** As a user, I want the Streamlit UI and backend engine to start together seamlessly, so that I have a complete working system with one command.

#### Acceptance Criteria

1. WHEN the launcher starts THEN the system SHALL launch the Streamlit UI as the primary process
2. WHEN the Streamlit UI starts THEN the system SHALL provide controls to start and stop the backend engine
3. WHEN the backend engine starts THEN the system SHALL write its process ID to a PID file for tracking
4. WHEN the Streamlit UI stops THEN the system SHALL gracefully terminate the backend engine if running
5. WHEN the backend engine crashes THEN the system SHALL log the error and allow restart via the UI

### Requirement 5

**User Story:** As a user, I want the database and configuration files to persist correctly, so that my trading data and settings are preserved across sessions.

#### Acceptance Criteria

1. WHEN the application first runs THEN the system SHALL create default configuration files if they do not exist
2. WHEN the database is accessed THEN the system SHALL ensure the SQLite WAL file remains paired with the database file
3. WHEN configuration files are modified THEN the system SHALL create backup files before saving changes
4. WHEN the application starts THEN the system SHALL validate that the database is accessible and not corrupted
5. WHEN the user updates configuration THEN the system SHALL persist changes to disk immediately

### Requirement 6

**User Story:** As a developer, I want the package structure to be logical and maintainable, so that I can easily update and extend the application.

#### Acceptance Criteria

1. WHEN the package is structured THEN the system SHALL organize code into logical directories (app, core, config, database)
2. WHEN dependencies are declared THEN the system SHALL maintain a complete and accurate requirements.txt file
3. WHEN the application imports modules THEN the system SHALL use relative imports within the package
4. WHEN new features are added THEN the system SHALL follow the established directory structure conventions
5. WHEN the package is distributed THEN the system SHALL include a README with clear usage instructions

### Requirement 7

**User Story:** As a user, I want clear error messages and validation, so that I can troubleshoot issues without technical support.

#### Acceptance Criteria

1. WHEN Python is not installed THEN the launcher SHALL display a clear error message and exit gracefully
2. WHEN the Python version is incompatible THEN the launcher SHALL warn the user and suggest the required version
3. WHEN dependency installation fails THEN the launcher SHALL display the error output and suggest solutions
4. WHEN configuration files are invalid THEN the application SHALL display validation errors with specific field names
5. WHEN the database cannot be accessed THEN the application SHALL log the error and prevent startup

### Requirement 8

**User Story:** As a user, I want the launcher to be resilient and self-healing, so that temporary issues do not prevent application startup.

#### Acceptance Criteria

1. WHEN the virtual environment is corrupted THEN the launcher SHALL detect the issue and recreate it
2. WHEN a dependency is missing THEN the launcher SHALL reinstall all dependencies automatically
3. WHEN the PID file is stale THEN the application SHALL clean it up and allow a fresh start
4. WHEN log directories are missing THEN the application SHALL create them automatically on startup
5. WHEN the launcher encounters a transient error THEN the system SHALL retry the operation with exponential backoff

### Requirement 9

**User Story:** As a user, I want the application to handle process lifecycle correctly, so that I can start and stop it reliably without orphaned processes.

#### Acceptance Criteria

1. WHEN the backend engine starts THEN the system SHALL create a new process group to isolate it from the UI
2. WHEN the stop command is issued THEN the system SHALL send SIGTERM to allow graceful shutdown
3. WHEN the process does not stop within timeout THEN the system SHALL force termination with SIGKILL
4. WHEN the application exits THEN the system SHALL clean up all temporary files and PID files
5. WHEN multiple instances are attempted THEN the system SHALL detect the running instance and prevent duplicate launches

### Requirement 10

**User Story:** As a user, I want the package to include sample configurations and documentation, so that I can understand how to configure the system for my needs.

#### Acceptance Criteria

1. WHEN the package is distributed THEN the system SHALL include a README.md with installation and usage instructions
2. WHEN the package is distributed THEN the system SHALL include sample configuration files with comments
3. WHEN the user first runs the application THEN the system SHALL create default configurations with sensible values
4. WHEN the user views the README THEN the documentation SHALL explain all configuration options clearly
5. WHEN the user encounters issues THEN the README SHALL include a troubleshooting section with common problems
