# Design Document

## Overview

This design document describes the architecture and implementation approach for the Order Book and Position Synchronization system. The system consists of three major components:

1. **Order Book Manager**: A high-performance SQLite-based persistence layer with async operations
2. **ZeroMQ Communication Bridge**: Inter-process messaging between Streamlit and the main application
3. **Position Sync UI**: Streamlit-based interface for position comparison and order injection

The design maintains backward compatibility with the existing order processing system while adding new capabilities for position tracking and reconciliation.

## Architecture

### System Context Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                     Stoxxo Order Processing System               │
│                                                                   │
│  ┌──────────────────┐                  ┌────────────────────┐   │
│  │  Streamlit App   │◄────ZeroMQ──────►│  Main Application  │   │
│  │  (config_manager)│    PUSH/PULL     │  (app.py)          │   │
│  │                  │                  │                    │   │
│  │  - Position Sync │                  │  - Order Processor │   │
│  │  - Single Order  │                  │  - Log Monitor     │   │
│  │  - CSV Upload    │                  │  - Adapters        │   │
│  └────────┬─────────┘                  └─────────┬──────────┘   │
│           │                                      │              │
│           │                                      │              │
│           └──────────────┐          ┌────────────┘              │
│                          │          │                           │
│                    ┌─────▼──────────▼─────┐                     │
│                    │   Order Book Manager │                     │
│                    │   (SQLite + WAL)     │                     │
│                    │                      │                     │
│                    │  - positions_current │                     │
│                    │  - positions_history │                     │
│                    └──────────────────────┘                     │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### Component Architecture

#### 1. Order Book Manager (`Order_Processor/core/order_book.py`)

**Purpose**: Provides high-performance async database operations for position tracking.

**Key Classes**:

```python
class OrderBookManager:
    """
    Async SQLite manager with WAL mode for concurrent operations.
    Single writer, multiple readers pattern.
    """
    
    def __init__(self, db_path: str, config: Config)
    async def initialize() -> None
    async def write_order(order: OrderObj) -> bool
    async def query_positions(strategy: str, date: Optional[datetime] = None) -> List[Dict]
    async def update_position(strategy: str, symbol: str, net_qty: int) -> bool
    async def cleanup_old_positions(days: int = 1) -> int
    async def clear_all_positions() -> bool
    async def close() -> None
```

**Database Schema**:

```sql
-- Current positions table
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
);

CREATE INDEX idx_strategy_date ON positions_current(strategy, last_updated);
CREATE INDEX idx_symbol ON positions_current(symbol);

-- Historical positions table (for archival)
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
);

CREATE INDEX idx_history_strategy_date ON positions_history(strategy, original_date);
```

**Implementation Details**:

- Uses `aiosqlite` for async operations
- Connection pool with max 10 connections for reads
- Single writer connection with exclusive lock
- WAL mode enabled: `PRAGMA journal_mode=WAL`
- Busy timeout: `PRAGMA busy_timeout=5000`
- Write operations use transactions for atomicity
- Retry logic: 3 attempts with exponential backoff (100ms, 200ms, 400ms)

**Position Update Logic**:

```python
async def write_order(self, order: OrderObj) -> bool:
    """
    Write order to positions_current table.
    BUY orders: positive quantity
    SELL orders: negative quantity
    """
    # Convert quantity based on order type
    signed_qty = order.quantity if order.order_type == OrderType.BUY else -order.quantity
    
    # Build symbol from components
    symbol = f"{order.index}_{order.strike}_{order.option_type.name}_{order.expiry}"
    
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
        order.strategy_tag, symbol, order.index, order.strike,
        order.option_type.name, order.expiry, signed_qty, order.order_id,
        signed_qty, order.order_id
    )
    
    return await self._execute_write(query, params)
```

#### 2. ZeroMQ Communication Bridge

**Purpose**: Enable reliable inter-process communication between Streamlit and main application.

**Architecture Pattern**: PUSH/PULL (one-way messaging)

**Components**:

```python
# In OrderProcessingSystem (Order_Processor/core/main.py)
class ZeroMQListener:
    """
    Async listener for incoming orders from Streamlit.
    Runs as background task in main application.
    """
    
    def __init__(self, order_processor: OrderProcessor, config: Config)
    async def start() -> None
    async def listen() -> None
    async def stop() -> None
    
    async def _process_message(self, message: bytes) -> None:
        """Deserialize and create OrderObj instances"""
```

```python
# In Streamlit App (config_manager.py)
class ZeroMQSender:
    """
    Async sender for pushing orders to main application.
    Context manager for proper resource cleanup.
    """
    
    def __init__(self, config_manager: ConfigManager)
    async def send_orders(self, orders: List[Dict]) -> bool
    async def send_single_order(self, order: Dict) -> bool
    def close() -> None
```

**Message Format** (JSON):

```json
{
    "type": "sync" | "single",
    "timestamp": "2025-11-09T10:30:00.000000",
    "orders": [
        {
            "strategy": "SIM1",
            "index": "NIFTY",
            "strike": "24000",
            "option_type": "CE",
            "expiry": "25-11-28",
            "quantity": 150,
            "order_type": "BUY",
            "exchange": "NFO",
            "product": "NRML"
        }
    ]
}
```

**Connection Configuration**:

```python
# Platform-specific addressing
if platform.system() == "Windows":
    ZEROMQ_ADDRESS = "tcp://127.0.0.1:5555"
else:
    ZEROMQ_ADDRESS = "ipc:///tmp/order_processor.ipc"
```

**Error Handling**:

- Connection retry: Every 5 seconds with exponential backoff
- Message validation before deserialization
- Timeout for send operations: 5 seconds
- Graceful degradation if main app is not running

#### 3. Position Sync UI (Streamlit Integration)

**New Tabs in config_manager.py**:

1. **Position Correction Tab**
2. **Single Order Tab**

**Position Correction Tab Components**:

```python
def render_position_correction(config_manager: ConfigManager):
    """
    Main UI for position synchronization.
    """
    # Strategy selection
    strategy = st.selectbox("Select Strategy", get_active_strategies())
    
    # CSV upload
    uploaded_file = st.file_uploader("Upload Stoxxo Positions CSV")
    
    if uploaded_file:
        # Parse CSV
        stoxxo_positions = parse_stoxxo_csv(uploaded_file)
        st.dataframe(stoxxo_positions)
        
        # Compare button
        if st.button("Compare Positions"):
            orderbook_positions = query_orderbook(strategy)
            differences = calculate_differences(stoxxo_positions, orderbook_positions)
            
            # Display comparison table
            display_comparison_table(differences)
            
            # Sync button (enabled only if differences exist)
            if has_differences(differences):
                if st.button("Sync Orders"):
                    send_sync_orders(differences)
```

**CSV Parsing Logic**:

```python
def parse_stoxxo_csv(file) -> List[Dict]:
    """
    Parse Stoxxo position CSV.
    Expected columns: Symbol, Net Qty, UserID
    """
    df = pd.read_csv(file)
    
    positions = []
    for _, row in df.iterrows():
        # Parse symbol: "NIFTY24000CE28NOV25"
        parsed = parse_symbol(row['Symbol'])
        
        positions.append({
            'strategy': row['UserID'],
            'index': parsed['index'],
            'strike': parsed['strike'],
            'option_type': parsed['option_type'],
            'expiry': parsed['expiry'],
            'net_qty': int(row['Net Qty'])
        })
    
    return positions
```

**Symbol Parsing** (reuse existing logic from `log_listner.py`):

```python
def parse_symbol(symbol: str) -> Dict[str, str]:
    """
    Parse Stoxxo symbol format: NIFTY24000CE28NOV25
    Returns: {index, strike, option_type, expiry}
    """
    # Reuse _parse_symbol_details from LogMonitor
    # Pattern: INDEX + STRIKE + CE/PE + DDMMMYY
    
    # Extract option type (CE/PE)
    if 'CE' in symbol:
        option_type = 'CE'
        parts = symbol.split('CE')
    elif 'PE' in symbol:
        option_type = 'PE'
        parts = symbol.split('PE')
    else:
        raise ValueError(f"Invalid symbol format: {symbol}")
    
    # Extract index and strike from first part
    left_part = parts[0]
    # Find where digits start for strike
    strike_start = next(i for i, c in enumerate(left_part) if c.isdigit())
    index = left_part[:strike_start]
    strike = left_part[strike_start:]
    
    # Extract expiry from second part
    expiry_raw = parts[1]  # e.g., "28NOV25"
    expiry = parse_expiry_date(expiry_raw)  # Convert to "25-11-28"
    
    return {
        'index': index,
        'strike': strike,
        'option_type': option_type,
        'expiry': expiry
    }
```

**Difference Calculation**:

```python
def calculate_differences(stoxxo_pos: List[Dict], orderbook_pos: List[Dict]) -> List[Dict]:
    """
    Calculate position differences.
    Returns list of orders needed to sync.
    """
    # Create lookup dict for orderbook positions
    ob_lookup = {
        f"{p['index']}_{p['strike']}_{p['option_type']}_{p['expiry']}": p['net_qty']
        for p in orderbook_pos
    }
    
    differences = []
    for stoxxo in stoxxo_pos:
        key = f"{stoxxo['index']}_{stoxxo['strike']}_{stoxxo['option_type']}_{stoxxo['expiry']}"
        ob_qty = ob_lookup.get(key, 0)
        diff = stoxxo['net_qty'] - ob_qty
        
        if diff != 0:
            differences.append({
                **stoxxo,
                'orderbook_qty': ob_qty,
                'difference': diff,
                'order_type': 'BUY' if diff > 0 else 'SELL',
                'quantity': abs(diff)
            })
    
    return differences
```

**Single Order Tab**:

```python
def render_single_order(config_manager: ConfigManager):
    """
    UI for manual single order submission.
    """
    with st.form("single_order_form"):
        strategy = st.selectbox("Strategy", get_active_strategies())
        index = st.selectbox("Index", get_indices())
        option_type = st.selectbox("Option Type", ["CE", "PE"])
        strike = st.number_input("Strike Price", min_value=0, step=50)
        expiry = st.date_input("Expiry Date")
        quantity = st.number_input("Quantity", min_value=1, step=1)
        order_type = st.selectbox("Order Type", ["BUY", "SELL"])
        
        submitted = st.form_submit_button("Submit Order")
        
        if submitted:
            order = {
                'strategy': strategy,
                'index': index,
                'strike': str(strike),
                'option_type': option_type,
                'expiry': format_expiry(expiry),
                'quantity': quantity,
                'order_type': order_type,
                'exchange': 'NFO',
                'product': 'NRML'
            }
            
            send_single_order(order)
```

## Components and Interfaces

### OrderBookManager Interface

```python
class OrderBookManager:
    """High-performance async order book manager"""
    
    async def initialize(self) -> None:
        """Initialize database and create tables"""
        
    async def write_order(self, order: OrderObj) -> bool:
        """Write order to positions_current (called by BaseAdapter)"""
        
    async def query_positions(
        self, 
        strategy: str, 
        date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Query positions by strategy and optional date"""
        
    async def update_position(
        self, 
        strategy: str, 
        symbol: str, 
        net_qty: int
    ) -> bool:
        """Manually update a single position"""
        
    async def cleanup_old_positions(self, days: int = 1) -> int:
        """Archive positions older than specified days"""
        
    async def clear_all_positions(self) -> bool:
        """Clear all positions (manual cleanup)"""
        
    async def close(self) -> None:
        """Close database connections"""
```

### ZeroMQListener Interface

```python
class ZeroMQListener:
    """Async listener for inter-process orders"""
    
    def __init__(
        self, 
        order_processor: OrderProcessor,
        order_book: OrderBookManager,
        config: Config
    ):
        """Initialize with order processor and config"""
        
    async def start(self) -> None:
        """Start listening for messages"""
        
    async def listen(self) -> None:
        """Main listen loop (runs as background task)"""
        
    async def _process_message(self, message: bytes) -> None:
        """Deserialize and create OrderObj instances"""
        
    async def stop(self) -> None:
        """Stop listener and close socket"""
```

### ZeroMQSender Interface

```python
class ZeroMQSender:
    """Async sender for Streamlit app"""
    
    def __init__(self, address: str):
        """Initialize with ZeroMQ address"""
        
    async def send_orders(self, orders: List[Dict]) -> bool:
        """Send batch of orders (for sync)"""
        
    async def send_single_order(self, order: Dict) -> bool:
        """Send single order"""
        
    def close(self) -> None:
        """Close socket"""
```

## Data Models

### Position Record

```python
@dataclass
class PositionRecord:
    """Represents a position in the order book"""
    strategy: str
    symbol: str
    index_name: str
    strike: str
    option_type: str
    expiry: str
    net_quantity: int
    last_order_id: str
    last_updated: datetime
```

### Sync Order Message

```python
@dataclass
class SyncOrderMessage:
    """Message format for ZeroMQ communication"""
    type: Literal["sync", "single"]
    timestamp: datetime
    orders: List[Dict[str, Any]]
    
    def to_json(self) -> str:
        """Serialize to JSON"""
        
    @classmethod
    def from_json(cls, json_str: str) -> 'SyncOrderMessage':
        """Deserialize from JSON"""
```

## Error Handling

### Database Errors

```python
class OrderBookError(Exception):
    """Base exception for order book errors"""

class DatabaseConnectionError(OrderBookError):
    """Failed to connect to database"""

class DatabaseWriteError(OrderBookError):
    """Failed to write to database"""

class DatabaseQueryError(OrderBookError):
    """Failed to query database"""
```

**Retry Strategy**:
- 3 attempts with exponential backoff
- Log each retry attempt
- Raise exception after final failure
- Critical errors logged for monitoring

### ZeroMQ Errors

```python
class ZeroMQError(Exception):
    """Base exception for ZeroMQ errors"""

class ConnectionError(ZeroMQError):
    """Failed to establish connection"""

class SendError(ZeroMQError):
    """Failed to send message"""

class DeserializationError(ZeroMQError):
    """Failed to deserialize message"""
```

**Error Handling Strategy**:
- Connection retry every 5 seconds
- Timeout for send operations (5s)
- Validation before deserialization
- Graceful degradation if main app offline

### CSV Parsing Errors

```python
class CSVParsingError(Exception):
    """Base exception for CSV parsing errors"""

class InvalidFormatError(CSVParsingError):
    """CSV format is invalid"""

class SymbolParsingError(CSVParsingError):
    """Failed to parse symbol"""
```

**User Feedback**:
- Display error message with row number
- Highlight problematic rows in UI
- Provide example of correct format
- Allow partial processing of valid rows

## Testing Strategy

### Unit Tests

**Order Book Manager**:
- Test database initialization
- Test write operations (BUY/SELL)
- Test position updates (upsert logic)
- Test query operations
- Test cleanup operations
- Test concurrent read/write
- Test error handling and retries

**ZeroMQ Communication**:
- Test message serialization/deserialization
- Test connection establishment
- Test send/receive operations
- Test error handling
- Test reconnection logic

**CSV Parsing**:
- Test symbol parsing (various formats)
- Test CSV validation
- Test error handling for invalid data
- Test edge cases (empty files, missing columns)

### Integration Tests

**End-to-End Position Sync**:
1. Upload CSV with known positions
2. Compare with order book
3. Generate sync orders
4. Send via ZeroMQ
5. Verify orders received by main app
6. Verify order book updated correctly

**Single Order Flow**:
1. Submit single order via UI
2. Verify ZeroMQ transmission
3. Verify OrderObj creation
4. Verify order added to queue
5. Verify order book update after execution

### Performance Tests

**Order Book Performance**:
- Measure write latency (target: <10ms p95)
- Measure read latency (target: <5ms p95)
- Test concurrent operations (1000 writes/sec)
- Test with large datasets (1M+ records)

**ZeroMQ Throughput**:
- Measure message throughput (target: 10k msg/sec)
- Test with large batches (1000+ orders)
- Measure end-to-end latency

## Integration Points

### BaseAdapter Integration

**Modification Point**: After successful order execution

```python
# In BaseAdapter._send_mapped_order() and _send_batch_mapped_order()
if response.status_code == 200:
    # Existing code...
    
    # NEW: Write to order book
    try:
        await self.order_book.write_order(order)
    except OrderBookError as e:
        logger.error(f"Failed to write order to book: {e}")
        # Don't fail the order, just log the error
    
    return OrderStatus.SENT, None
```

### OrderProcessingSystem Integration

**Modification Point**: System initialization

```python
class OrderProcessingSystem:
    def __init__(self, config: Config):
        # Existing initialization...
        
        # NEW: Initialize order book
        self.order_book = OrderBookManager(
            db_path=config.ORDER_BOOK_DB_PATH,
            config=config
        )
        
        # NEW: Initialize ZeroMQ listener
        self.zeromq_listener = ZeroMQListener(
            order_processor=self.order_processor,
            order_book=self.order_book,
            config=config
        )
        
    async def start(self):
        # Existing startup...
        
        # NEW: Initialize order book
        await self.order_book.initialize()
        
        # NEW: Start ZeroMQ listener
        await self.zeromq_listener.start()
```

### Streamlit App Integration

**New Tabs**:

```python
def main():
    # Existing tabs...
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "⚙️ Application Config",
        "📈 Strategy Config",
        "🔌 Adapter Config",
        "🗺️ Mappings",
        "🔄 Position Correction",  # NEW
        "📝 Single Order"  # NEW
    ])
    
    # Existing tab rendering...
    
    with tab5:
        render_position_correction(config_manager)
    
    with tab6:
        render_single_order(config_manager)
```

## Configuration

### New Config Parameters (config.json)

```json
{
    "ORDER_BOOK_DB_PATH": "./order_book.db",
    "ZEROMQ_ADDRESS": "tcp://127.0.0.1:5555",
    "ZEROMQ_TIMEOUT": 5000,
    "ORDER_BOOK_CLEANUP_ENABLED": true,
    "ORDER_BOOK_CLEANUP_TIME": "00:00",
    "ORDER_BOOK_RETENTION_DAYS": 1
}
```

### Environment Variables

```bash
# For Streamlit app
ZEROMQ_ADDRESS=tcp://127.0.0.1:5555
ORDER_BOOK_DB_PATH=./order_book.db
```

## Deployment Considerations

### Database File Location

- Default: `./order_book.db` (same directory as app.py)
- Configurable via `ORDER_BOOK_DB_PATH`
- Ensure write permissions
- Consider backup strategy

### ZeroMQ Port Configuration

- Windows: TCP on port 5555
- Linux: IPC socket in /tmp
- Firewall rules if needed
- Port conflict detection

### Process Coordination

- Main app must start before Streamlit for ZeroMQ
- Graceful handling if main app restarts
- Connection retry logic in Streamlit
- Status indicator in UI

### Performance Tuning

- SQLite WAL checkpoint interval
- ZeroMQ high water mark (HWM)
- Connection pool sizing
- Batch size optimization

## Security Considerations

### Database Access

- File permissions (read/write for app user only)
- No SQL injection (parameterized queries)
- Input validation for all user data

### ZeroMQ Communication

- Localhost-only binding (no external access)
- Message validation before processing
- Size limits on messages (prevent DoS)

### CSV Upload

- File size limits (max 10MB)
- Format validation
- Sanitize user input
- No arbitrary code execution

## Monitoring and Logging

### Key Metrics

- Order book write latency (p50, p95, p99)
- Order book read latency (p50, p95, p99)
- ZeroMQ message throughput
- Position sync success rate
- Database size growth

### Log Events

- Order book writes (with order details)
- Position updates (old vs new quantity)
- ZeroMQ messages sent/received
- CSV parsing errors
- Database errors and retries
- Cleanup operations

### Alerts

- Database write failures
- ZeroMQ connection failures
- Position sync failures
- Database size exceeds threshold
- High error rates

## Future Enhancements

1. **Real-time Position Dashboard**: Live view of current positions
2. **Position Alerts**: Notify when positions exceed thresholds
3. **Audit Trail**: Complete history of all position changes
4. **Multi-Strategy Sync**: Sync multiple strategies simultaneously
5. **Automated Reconciliation**: Scheduled position checks
6. **Position Analytics**: P&L tracking, exposure analysis
7. **WebSocket Support**: Real-time updates to Streamlit UI
8. **Database Replication**: High availability setup
