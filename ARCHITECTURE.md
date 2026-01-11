# Stoxxo Trading Application - Architecture Overview

## System Components

```
┌─────────────────────────────────────────────────────────────┐
│                    USER INTERACTION                          │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   LAUNCHER SCRIPT                            │
│  (run_windows.bat / run_unix.sh)                            │
│                                                              │
│  • Checks Python 3.11+                                       │
│  • Creates/activates virtual environment                     │
│  • Installs dependencies                                     │
│  • Launches Streamlit UI                                     │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│              STREAMLIT UI (app/launcher.py)                  │
│              Running on http://localhost:8501                │
│                                                              │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Configuration Manager (app/ui/config_manager.py)      │ │
│  │                                                         │ │
│  │  • System Control (Start/Stop Backend)                 │ │
│  │  • Configuration Editor (JSON/YAML)                    │ │
│  │  • Order Book Viewer                                   │ │
│  │  • Position Sync                                       │ │
│  │  • Manual Order Submission                             │ │
│  │  • User Management                                     │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  Controls Backend via:                                       │
│  • subprocess.Popen() - Start backend                        │
│  • psutil.Process() - Monitor/Stop backend                   │
│  • app.pid file - Track process IDs                          │
└─────────────────────────────────────────────────────────────┘
                              │
                              │ Manages
                              ▼
┌─────────────────────────────────────────────────────────────┐
│           BACKEND ENGINE (app/engine/app.py)                 │
│           Separate Python Process                            │
│                                                              │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Order Processing System (core/main.py)                │ │
│  │                                                         │ │
│  │  ┌──────────────────────────────────────────────────┐  │ │
│  │  │  Log Monitor (core/log_listner.py)              │  │ │
│  │  │  • Watches logs/ directory                       │  │ │
│  │  │  • Parses CSV trading signals                    │  │ │
│  │  │  • Validates trading hours                       │  │ │
│  │  └──────────────────────────────────────────────────┘  │ │
│  │                        │                                 │ │
│  │                        ▼                                 │ │
│  │  ┌──────────────────────────────────────────────────┐  │ │
│  │  │  Order Processor (core/order_processor.py)       │  │ │
│  │  │  • Async order queue                             │  │ │
│  │  │  • Batch processing                              │  │ │
│  │  │  • Retry logic                                   │  │ │
│  │  └──────────────────────────────────────────────────┘  │ │
│  │                        │                                 │ │
│  │                        ▼                                 │ │
│  │  ┌──────────────────────────────────────────────────┐  │ │
│  │  │  Platform Adapters (core/adapters.py)           │  │ │
│  │  │  • Tradetron API                                 │  │ │
│  │  │  • Algotest API                                  │  │ │
│  │  │  • Rate limiting                                 │  │ │
│  │  │  • Error handling                                │  │ │
│  │  └──────────────────────────────────────────────────┘  │ │
│  │                        │                                 │ │
│  │                        ▼                                 │ │
│  │  ┌──────────────────────────────────────────────────┐  │ │
│  │  │  Order Book Manager (core/order_book.py)         │  │ │
│  │  │  • SQLite database                               │  │ │
│  │  │  • Position tracking                             │  │ │
│  │  │  • Order history                                 │  │ │
│  │  └──────────────────────────────────────────────────┘  │ │
│  │                                                         │ │
│  │  ┌──────────────────────────────────────────────────┐  │ │
│  │  │  ZeroMQ Listener (core/zeromq_listener.py)       │  │ │
│  │  │  • Receives orders from UI                       │  │ │
│  │  │  • Position sync commands                        │  │ │
│  │  │  • Manual order submission                       │  │ │
│  │  └──────────────────────────────────────────────────┘  │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                  EXTERNAL SYSTEMS                            │
│                                                              │
│  • Tradetron API (webhook-based)                            │
│  • Algotest API (REST API)                                  │
└─────────────────────────────────────────────────────────────┘
```

---

## Process Lifecycle

### Startup Sequence

```
1. User runs launcher script
   └─> run_windows.bat or run_unix.sh

2. Launcher checks environment
   ├─> Python 3.11+ installed?
   ├─> Virtual environment exists?
   └─> Dependencies installed?

3. Launcher starts Streamlit UI
   └─> python -m streamlit run app/ui/config_manager.py

4. User logs into UI
   └─> Default: admin/admin

5. User clicks "Start Backend Engine"
   ├─> UI checks for zombie processes
   ├─> Kills any zombies found
   ├─> Starts new backend process
   └─> Writes PID to app.pid file

6. Backend initializes
   ├─> Loads configuration
   ├─> Connects to database
   ├─> Starts file monitor
   ├─> Opens ZeroMQ listener
   └─> Ready to process orders
```

### Shutdown Sequence

```
1. User clicks "Stop Backend Engine"
   └─> UI sends SIGTERM to backend

2. Backend receives shutdown signal
   ├─> Stops accepting new orders
   ├─> Completes in-flight orders (max 10s)
   ├─> Closes file monitors
   ├─> Closes database connections
   ├─> Closes ZeroMQ listener
   └─> Exits gracefully

3. UI removes PID from app.pid
   └─> File kept for zombie tracking

4. User presses Ctrl+C in terminal
   └─> Streamlit UI shuts down

5. Launcher script exits
   └─> Virtual environment deactivated
```

### Emergency Shutdown

```
1. User force-kills processes
   └─> taskkill /F or kill -9

2. Processes terminate immediately
   └─> PID remains in app.pid (zombie)

3. Next startup
   ├─> UI detects zombie PID
   ├─> Verifies process is dead
   ├─> Removes PID from file
   └─> Starts fresh
```

---

## Process Isolation

### Windows
```
Backend Process:
├─> CREATE_NEW_PROCESS_GROUP flag
├─> Isolated from UI process tree
└─> Can be killed independently

UI Process:
├─> Standard process
└─> Manages backend via PID
```

### Unix/Linux
```
Backend Process:
├─> start_new_session=True
├─> New process group leader
└─> Can be killed with process group

UI Process:
├─> Standard process
└─> Manages backend via PID
```

---

## PID File Management

### File Structure: `app.pid`

```
12345
67890
```

Each line = one process ID (historical tracking)

### Operations

**On Startup:**
```python
1. Read all PIDs from app.pid
2. For each PID:
   - Check if process exists
   - Check if it's our app (app.py in cmdline)
   - If zombie: kill -9 and remove from file
   - If stale: remove from file
3. Start new process
4. Append new PID to file
```

**On Shutdown:**
```python
1. Read current PID from app.pid
2. Send SIGTERM to process
3. Wait up to 10 seconds
4. If timeout: send SIGKILL
5. Remove PID from file (keep file)
6. Clear session state
```

**File Never Deleted:**
- Preserves history for debugging
- Tracks zombie processes
- Enables automatic cleanup

---

## Communication Channels

### UI ↔ Backend

**Control Plane:**
```
UI → Backend: subprocess.Popen() (start)
UI → Backend: psutil.Process.terminate() (stop)
UI → Backend: psutil.Process.kill() (force stop)
```

**Data Plane:**
```
UI → Backend: ZeroMQ PUSH socket (tcp://127.0.0.1:5555)
  - Position sync orders
  - Manual order submission
```

### Backend ↔ External APIs

**Tradetron:**
```
Backend → Tradetron: HTTP POST (webhook)
  - Order submission
  - Strategy-specific URLs
```

**Algotest:**
```
Backend → Algotest: HTTP POST (REST API)
  - Order submission
  - Rate-limited requests
```

---

## Data Flow

### Order Processing Flow

```
1. CSV Signal File Created
   └─> logs/YYYY-MM-DD/signals.csv

2. File Monitor Detects Change
   └─> Watchdog FileSystemEventHandler

3. CSV Parsed
   ├─> Extract: symbol, action, quantity, strategy
   └─> Validate: trading hours, format

4. Order Created
   └─> OrderObj with all details

5. Order Queued
   └─> AsyncIO queue (FIFO)

6. Order Processed
   ├─> Apply multipliers
   ├─> Check position limits
   └─> Route to platform(s)

7. API Call Made
   ├─> Tradetron webhook
   └─> Algotest REST API

8. Response Handled
   ├─> Success: Update order book
   ├─> Failure: Retry with backoff
   └─> Log result

9. Database Updated
   └─> SQLite order_book.db
```

### Position Sync Flow

```
1. User Uploads CSV
   └─> Stoxxo position export

2. CSV Parsed
   └─> Extract positions by strategy

3. Order Book Queried
   └─> Get current positions

4. Differences Calculated
   └─> Stoxxo qty - OrderBook qty

5. Sync Orders Generated
   └─> BUY/SELL to match

6. Orders Sent via ZeroMQ
   └─> Backend receives and processes

7. Positions Updated
   └─> Order book synchronized
```

---

## Configuration Management

### Configuration Files

```
config/
├── config.json          # System settings
│   ├── Workers, timeouts
│   ├── Trading hours
│   ├── Platform flags
│   └── Paths (relative)
│
├── config.yaml          # Strategy config
│   ├── Strategy definitions
│   ├── Symbol mappings
│   ├── Lot sizes
│   └── Expiry dates
│
└── auth_config.json     # User credentials
    └── Bcrypt password hash
```

### Hot Reload

**Supported:**
- ❌ config.json - Requires backend restart
- ❌ config.yaml - Requires backend restart
- ✅ auth_config.json - Takes effect immediately

**To Apply Changes:**
1. Edit configuration in UI
2. Save changes
3. Stop backend engine
4. Start backend engine
5. New config loaded

---

## Error Handling

### Graceful Degradation

```
Order Processing Error:
├─> Retry with exponential backoff
├─> Max 3 attempts
├─> Log error details
└─> Continue processing other orders

API Timeout:
├─> Mark order as failed
├─> Log timeout
└─> Don't block queue

Database Error:
├─> Retry transaction
├─> Log error
└─> Continue operation

File Monitor Error:
├─> Restart monitor
├─> Log error
└─> Resume watching
```

### Recovery Mechanisms

```
Zombie Process:
└─> Auto-detected and killed on startup

Stale PID:
└─> Auto-removed from app.pid

Corrupted Config:
└─> Validation error shown in UI

Database Lock:
└─> WAL mode prevents most locks
```

---

## Security Considerations

### Authentication
- Bcrypt password hashing
- Session-based login
- Password change required on first login

### Process Isolation
- Backend runs in separate process group
- UI cannot be killed by backend crash
- Backend cannot kill UI

### File Permissions
- Config files: User read/write only
- Database: User read/write only
- Logs: User read/write only

### Network Security
- ZeroMQ: localhost only (127.0.0.1)
- Streamlit: localhost only (default)
- External APIs: HTTPS only

---

## Performance Characteristics

### Throughput
- **Orders/second:** 50-100 (rate-limited by APIs)
- **Queue size:** 10,000 orders
- **Batch size:** 50 orders per batch

### Latency
- **File detection:** < 1 second
- **Order processing:** 100-500ms
- **API call:** 200-2000ms (network dependent)
- **Database write:** < 10ms

### Resource Usage
- **RAM:** 100-200 MB (UI + Backend)
- **CPU:** < 5% idle, 10-20% under load
- **Disk:** Minimal (logs + database)

---

## Monitoring & Observability

### Logs
```
logs/YYYY-MM-DD/
├── all.log          # All messages
├── error.log        # Errors only
├── orders.log       # Order tracking
└── debug.log        # Debug info
```

### Metrics (via UI)
- Backend status (Running/Stopped)
- Process ID
- Uptime
- Order count
- Position summary

### Health Checks
- Process alive check (psutil)
- Database connectivity
- File monitor status
- ZeroMQ listener status

---

This architecture ensures:
✅ Clean separation of concerns
✅ Graceful startup and shutdown
✅ Automatic zombie process cleanup
✅ Robust error handling
✅ Easy monitoring and debugging
