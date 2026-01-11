# Implementation Plan

- [x] 1. Create Order Book Manager with SQLite and async operations





  - Create `Order_Processor/core/order_book.py` with `OrderBookManager` class 
  - Implement database initialization with WAL mode and schema creation
  - Implement async write_order method with upsert logic for position updates
  - Implement async query_positions method with strategy and date filtering
  - Implement async update_position method for manual corrections
  - Implement async cleanup_old_positions method with archival to history table
  - Implement async clear_all_positions method for manual cleanup
  - Add retry logic with exponential backoff for all database operations
  - Add comprehensive logging for all database operations
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.4, 2.5, 3.1, 3.2, 3.3, 3.4, 3.5, 4.1, 4.2, 4.3, 4.4, 4.5, 5.1, 5.2, 5.3, 5.4, 5.5, 12.1, 12.2, 12.3, 13.1, 13.2, 14.1, 14.2_

- [x] 2. Integrate Order Book with BaseAdapter for automatic position tracking





  - Modify `Order_Processor/core/adapters.py` BaseAdapter class
  - Add order_book parameter to BaseAdapter.__init__
  - Add order book write call in _send_mapped_order after successful HTTP 200 response
  - Add order book write call in _send_batch_mapped_order after successful batch send
  - Implement logic to write each order in grouped batches individually
  - Add error handling to prevent order failure if order book write fails
  - Add logging for all order book write operations with order details
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 11.1, 11.2, 11.3, 11.4, 11.5_

- [x] 3. Create ZeroMQ listener in main application

  - Create `Order_Processor/core/zeromq_listener.py` with `ZeroMQListener` class
  - Implement platform-specific address binding (TCP for Windows, IPC for Linux)
  - Implement async start method to bind PULL socket
  - Implement async listen method as background task for receiving messages
  - Implement _process_message method to deserialize JSON and create OrderObj instances
  - Add validation for all required fields in received messages
  - Implement logic to add created OrderObj instances to OrderProcessor.order_queue
  - Implement async stop method for graceful shutdown
  - Add comprehensive error handling for connection and deserialization errors
  - Add logging for all received messages and connection status
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 9.6, 9.7, 9.8, 12.4, 12.5, 12.7, 13.5, 14.5_

- [x] 4. Integrate ZeroMQ listener with OrderProcessingSystem





  - Modify `Order_Processor/core/main.py` OrderProcessingSystem class
  - Add order_book initialization in __init__ method
  - Add zeromq_listener initialization in __init__ method
  - Pass order_book instance to BaseAdapter during adapter registration
  - Add order_book.initialize() call in start method
  - Add zeromq_listener.start() call in start method as background task
  - Add order_book.close() call in stop method
  - Add zeromq_listener.stop() call in stop method
  - Add startup validation for order book accessibility
  - _Requirements: 8.4, 8.6, 15.4, 15.5, 15.6_


- [x] 5. Add configuration parameters for Order Book and ZeroMQ












  - Modify `Order_Processor/core/config.py` Config class
  - Add ORDER_BOOK_DB_PATH field with default value "./order_book.db"
  - Add ZEROMQ_ADDRESS field with platform-specific default
  - Add ZEROMQ_TIMEOUT field with default 5000ms
  - Add ORDER_BOOK_CLEANUP_ENABLED field with default True
  - Add ORDER_BOOK_CLEANUP_TIME field with default "00:00"
  - Add ORDER_BOOK_RETENTION_DAYS field with default 1
  - Add validators for all new configuration fields
  - Update config.json with new parameters
  - _Requirements: 15.1, 15.2, 15.3_




- [x] 6. Create ZeroMQ sender for Streamlit app


  - Create helper module `zeromq_sender.py` in root directory
  - Implement `ZeroMQSender` class with async send operations
  - Implement platform-specific address connection (TCP for Windows, IPC for Linux)
  - Implement async send_orders method for batch order sending
  - Implement async send_single_order method for single order sending
  - Implement message serialization to JSON format
  - Add timeout handling for send operations (5 seconds)
  - Add connection retry logic with exponential backoff
  - Implement close method for socket cleanup
  - Add error handling and logging for all operations
  - _Requirements: 8.3, 9.2, 9.3, 9.4, 9.5, 12.6, 13.3_
-
- [x] 7. Create CSV parsing utilities for Stoxxo positions






- [-] 7. Create CSV parsing utilities for Stoxxo positions


  - Create helper module `position_parser.py` in root directory
  - Implement parse_stoxxo_csv function to read CSV with pandas
  - Implement parse_symbol function reusing logic from log_listner.py
  - Add extraction logic for index, strike, option_type, and expiry from symbol
  - Implement parse_expiry_date function to convert date formats
  - Add validation for all parsed fields
  - Add error handling with row-level error reporting

  - Return list of dictionaries with parsed position data

 - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 12.6, 14.4_
- [-] 8. Create position difference calculation logic

- [ ] 8. Create position difference calculation logic

  - Add calculate_differences function to `position_parser.py`
  - Implement logic to create lookup dictionary from order book positions
  - Implement comparison logic to calculate difference for each Stoxxo position
  - Determine order_type (BUY if difference > 0, SELL if difference < 0)
  - Calculate absolute quantity from difference
  - Return list of difference orders with all required fields
  - Add validation to ensure strategy exists in config.yaml
  - _Requirements: 7.1, 7.2, 7.3, 9.2, 9.3, 9.4, 14.6_

- [ ] 9. Create Position Correction tab in Streamlit app
  - Modify `config_manager.py` to add new tab "🔄 Position Correction"
  - Implement render_position_correction function
  - Add strategy dropdown populated from config.yaml active strategies
  - Add CSV file uploader widget with validation
  - Implement CSV parsing and preview display using parse_stoxxo_csv
  - Add "Compare Positions" button
  - Implement order book query using OrderBookManager
  - Implement difference calculation and display in table format
  - Add highlighting for rows with differences (red color)
  - Add summary display (Total Positions, Matching, Discrepancies)
  - Add "Sync Orders" button (enabled only after comparison with differences)
  - Implement order sending via ZeroMQSender
  - Add confirmation message after successful send
  - Disable "Sync Orders" button after sending to prevent duplicates
  - Add error handling and user-friendly error messages
  - _Requirements: 6.1, 6.7, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 9.1, 9.2, 9.5, 9.9, 9.10, 12.6, 13.4_

- [ ] 10. Create Single Order tab in Streamlit app
  - Modify `config_manager.py` to add new tab "📝 Single Order"
  - Implement render_single_order function
  - Add strategy dropdown populated from config.yaml
  - Add index dropdown populated from index_mappings in config.yaml
  - Add option_type dropdown with CE/PE options
  - Add strike number input with validation (positive numbers)
  - Add expiry date input with validation (future dates only)
  - Add quantity number input with validation (positive integers)
  - Add order_type dropdown with BUY/SELL options
  - Add "Submit Order" button
  - Implement order serialization to JSON format
  - Implement order sending via ZeroMQSender
  - Add confirmation message after successful send
  - Add error handling and validation messages
  - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 12.6_

- [ ] 11. Add scheduled cleanup task for order book
  - Modify `Order_Processor/core/order_book.py` OrderBookManager class
  - Implement async scheduled_cleanup method using asyncio
  - Add logic to run cleanup at configured time (default 00:00 IST)
  - Implement archival of old positions to positions_history table
  - Add transaction handling for atomic archival and deletion
  - Add logging for cleanup operations with record counts
  - Integrate scheduled_cleanup as background task in OrderProcessingSystem
  - _Requirements: 4.2, 4.3, 4.5_

- [ ] 12. Add order book query functionality to Streamlit app
  - Create helper module `order_book_client.py` in root directory
  - Implement async query_orderbook function to read from SQLite database
  - Add connection handling with proper async operations
  - Implement query by strategy and current date (IST timezone)
  - Return positions as list of dictionaries
  - Add error handling for database connection issues
  - Add caching to avoid repeated queries during same session
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

- [ ] 13. Implement manual position correction in Streamlit app
  - Add "Manual Correction" section to Position Correction tab
  - Add input fields for strategy, symbol components, and net quantity
  - Add "Update Position" button
  - Implement direct database update using OrderBookManager
  - Add validation for strategy existence in config.yaml
  - Add confirmation dialog before applying correction
  - Display success/error message after operation
  - Add logging for all manual corrections with user identifier
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

- [ ] 14. Add comprehensive error handling and logging
  - Create custom exception classes in `Order_Processor/core/exceptions.py`
  - Define OrderBookError, DatabaseConnectionError, DatabaseWriteError, DatabaseQueryError
  - Define ZeroMQError, ConnectionError, SendError, DeserializationError
  - Define CSVParsingError, InvalidFormatError, SymbolParsingError
  - Add try-catch blocks with specific exception handling in all modules
  - Add structured logging with loguru for all operations
  - Add correlation IDs for tracking order flow across components
  - Implement user-friendly error messages in Streamlit UI
  - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7_

- [ ] 15. Add data validation and integrity checks
  - Add validation in OrderBookManager for net_quantity limits (±1,000,000)
  - Add validation in BaseAdapter to verify order status before writing
  - Add validation in ZeroMQListener for all required message fields
  - Add validation in Streamlit for CSV format and data types
  - Add validation for strategy_tag against loaded config.yaml
  - Implement transaction handling in all database write operations
  - Add database constraints for referential integrity
  - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6_

- [ ] 16. Update requirements.txt with new dependencies
  - Add aiosqlite for async SQLite operations
  - Add pyzmq for ZeroMQ messaging
  - Add pandas for CSV processing (if not already present)
  - Add pytz for timezone handling (if not already present)
  - Verify all version compatibility with existing dependencies
  - _Requirements: 1.1, 8.1, 6.2_

- [ ] 17. Create documentation and usage guide
  - Create README_ORDER_BOOK.md with overview and architecture
  - Document CSV format requirements for Stoxxo positions
  - Document ZeroMQ configuration for different platforms
  - Add troubleshooting guide for common issues
  - Document database schema and query examples
  - Add examples for manual position correction
  - Document configuration parameters in config.json
  - _Requirements: 15.1, 15.2, 15.3_
