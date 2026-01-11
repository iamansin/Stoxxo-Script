# Requirements Document

## Introduction

This document specifies the requirements for implementing an Order Book and Position Synchronization system for the Stoxxo Order Processing application. The system enables real-time position tracking, position reconciliation with external platforms, and manual order injection through a Streamlit-based management interface. The implementation uses SQLite with WAL mode for high-performance async operations and ZeroMQ for inter-process communication between the Streamlit frontend and the main order processing application.

## Glossary

- **Order Book**: A persistent SQLite database that maintains current net positions for all traded instruments, organized by strategy, symbol, and other identifying attributes.
- **Position Sync**: The process of reconciling positions between the Order Book and external trading platforms (Stoxxo) by calculating differences and generating corrective orders.
- **OrderObj**: The standardized order data model used throughout the application (defined in `Order_Processor/core/models.py`).
- **Streamlit App**: The web-based configuration management interface (`config_manager.py`) running as a separate process.
- **Main Application**: The core order processing system (`Order_Processor/app.py`) running as a separate process.
- **ZeroMQ**: A high-performance asynchronous messaging library used for inter-process communication.
- **WAL Mode**: Write-Ahead Logging mode in SQLite that enables concurrent reads and writes.
- **Net Quantity**: The cumulative position for an instrument, calculated as BUY quantities (positive) minus SELL quantities (negative).
- **Strategy Tag**: A unique identifier for a trading strategy (e.g., "SIM1") as defined in `config.yaml`.
- **Symbol**: A composite identifier containing index, strike price, option type, and expiry date.
- **BaseAdapter**: The parent class for all trading platform adapters where order execution is confirmed.
- **IST**: Indian Standard Time (UTC+5:30), the timezone used for all date/time operations.

## Requirements

### Requirement 1: Order Book Database Management

**User Story:** As a system administrator, I want a high-performance order book that tracks all positions in real-time, so that I can maintain accurate position records and enable position reconciliation.

#### Acceptance Criteria

1. THE **Order Book System** SHALL use SQLite database with PRAGMA journal_mode=WAL for concurrent read/write operations.

2. THE **Order Book System** SHALL maintain a `positions_current` table with columns: strategy (TEXT), symbol (TEXT), index (TEXT), strike (TEXT), option_type (TEXT), expiry (TEXT), net_quantity (INTEGER), last_order_id (TEXT), last_updated (TIMESTAMP).

3. THE **Order Book System** SHALL create a composite unique constraint on (strategy, symbol) in the `positions_current` table.

4. THE **Order Book System** SHALL provide async write operations that complete within 10 milliseconds for 95% of writes under normal load.

5. THE **Order Book System** SHALL provide async read operations that complete within 5 milliseconds for 95% of reads under normal load.

### Requirement 2: Position Update on Order Execution

**User Story:** As the order processing system, I want to automatically update the order book when orders are successfully executed, so that position records remain accurate without manual intervention.

#### Acceptance Criteria

1. WHEN an order is successfully sent by any adapter, THE **BaseAdapter** SHALL write the order to the Order Book.

2. WHEN writing a BUY order, THE **BaseAdapter** SHALL convert the quantity to a positive integer before updating net_quantity.

3. WHEN writing a SELL order, THE **BaseAdapter** SHALL convert the quantity to a negative integer before updating net_quantity.

4. IF an order with matching (strategy, symbol) exists, THE **BaseAdapter** SHALL update net_quantity using: `net_quantity = net_quantity + signed_quantity`.

5. IF an order with matching (strategy, symbol) does not exist, THE **BaseAdapter** SHALL insert a new record with the signed quantity as net_quantity.

6. IF an order fails to send (status != SENT), THE **BaseAdapter** SHALL NOT write or update the Order Book.

7. THE **BaseAdapter** SHALL log all Order Book write operations with order_id, strategy, symbol, and resulting net_quantity.

### Requirement 3: Position Query and Retrieval

**User Story:** As a trader, I want to query current positions by strategy and date, so that I can review my exposure and make informed trading decisions.

#### Acceptance Criteria

1. THE **Order Book System** SHALL provide a method to query positions by strategy_tag that returns all positions for that strategy.

2. THE **Order Book System** SHALL provide a method to query positions by strategy_tag and date (IST timezone) that returns positions updated on that date.

3. WHEN querying by date, THE **Order Book System** SHALL use IST timezone for date comparison.

4. THE **Order Book System** SHALL return query results as a list of dictionaries containing: strategy, symbol, index, strike, option_type, expiry, net_quantity, last_order_id, last_updated.

5. THE **Order Book System** SHALL return an empty list when no positions match the query criteria.

### Requirement 4: Position History Cleanup

**User Story:** As a system administrator, I want to automatically clean up old position records, so that the database remains performant and storage usage is controlled.

#### Acceptance Criteria

1. THE **Order Book System** SHALL provide a method to clear all records from the `positions_current` table.

2. THE **Order Book System** SHALL provide a scheduled cleanup task that runs daily at 00:00 IST.

3. WHEN the scheduled cleanup runs, THE **Order Book System** SHALL archive positions older than 1 day to a `positions_history` table.

4. THE **Order Book System** SHALL provide a manual cleanup method that can be invoked via API.

5. THE **Order Book System** SHALL log all cleanup operations with timestamp and number of records affected.

### Requirement 5: Manual Position Correction

**User Story:** As a trader, I want to manually correct individual positions, so that I can fix discrepancies without uploading a full position file.

#### Acceptance Criteria

1. THE **Order Book System** SHALL provide a method to update a single position by (strategy, symbol).

2. WHEN updating a position that exists, THE **Order Book System** SHALL replace the net_quantity with the provided value.

3. WHEN updating a position that does not exist, THE **Order Book System** SHALL create a new record with the provided net_quantity.

4. THE **Order Book System** SHALL validate that strategy exists in the loaded YAML configuration before allowing updates.

5. THE **Order Book System** SHALL log all manual position corrections with user identifier, timestamp, old value, and new value.

### Requirement 6: Stoxxo Position CSV Upload and Parsing

**User Story:** As a trader, I want to upload a CSV file containing positions from Stoxxo, so that I can compare them with my order book positions.

#### Acceptance Criteria

1. THE **Streamlit App** SHALL provide a file upload widget that accepts CSV files in the Position Correction tab.

2. THE **Streamlit App** SHALL parse uploaded CSV files with columns: Symbol, Net Qty, UserID.

3. WHEN parsing the Symbol column, THE **Streamlit App** SHALL extract index, strike, option_type (CE/PE), and expiry using the same parsing logic as `log_listner.py`.

4. THE **Streamlit App** SHALL map the UserID column to strategy_tag.

5. THE **Streamlit App** SHALL validate that all parsed strategy_tag values exist in the loaded `config.yaml`.

6. IF parsing fails for any row, THE **Streamlit App** SHALL display an error message with the row number and reason.

7. THE **Streamlit App** SHALL display a preview of parsed positions before comparison.

### Requirement 7: Position Difference Calculation

**User Story:** As a trader, I want to compare uploaded Stoxxo positions with my order book positions, so that I can identify discrepancies that need correction.

#### Acceptance Criteria

1. THE **Streamlit App** SHALL provide a "Compare Positions" button in the Position Correction tab.

2. WHEN the user clicks "Compare Positions", THE **Streamlit App** SHALL query the Order Book for positions matching the selected strategy.

3. THE **Streamlit App** SHALL calculate position differences as: `difference = stoxxo_net_qty - orderbook_net_qty`.

4. THE **Streamlit App** SHALL display differences in a table with columns: Symbol, Index, Strike, Option Type, Expiry, Stoxxo Qty, OrderBook Qty, Difference.

5. THE **Streamlit App** SHALL highlight rows where difference != 0 in red color.

6. THE **Streamlit App** SHALL display a summary showing: Total Positions, Matching Positions, Discrepancies Found.

7. IF no discrepancies are found, THE **Streamlit App** SHALL display a success message: "All positions are in sync".

### Requirement 8: ZeroMQ Inter-Process Communication Setup

**User Story:** As the system, I want to establish reliable communication between the Streamlit app and the main application, so that orders can be transmitted for processing.

#### Acceptance Criteria

1. THE **Main Application** SHALL create a ZeroMQ PULL socket that binds to `tcp://127.0.0.1:5555` on Windows.

2. THE **Main Application** SHALL create a ZeroMQ PULL socket that binds to `ipc:///tmp/order_processor.ipc` on Linux.

3. THE **Streamlit App** SHALL create a ZeroMQ PUSH socket that connects to the same address as the Main Application's PULL socket.

4. THE **Main Application** SHALL start the ZeroMQ listener as an async background task during system initialization.

5. THE **ZeroMQ Listener** SHALL use non-blocking async operations for all socket operations.

6. THE **Main Application** SHALL log ZeroMQ connection status (bound/connected) at startup.

7. THE **Main Application** SHALL gracefully close the ZeroMQ socket during shutdown.

### Requirement 9: Order Synchronization via ZeroMQ

**User Story:** As a trader, I want to send position correction orders from the Streamlit app to the main application, so that discrepancies can be automatically corrected.

#### Acceptance Criteria

1. THE **Streamlit App** SHALL provide a "Sync Orders" button that is enabled only after position comparison.

2. WHEN the user clicks "Sync Orders", THE **Streamlit App** SHALL serialize difference orders as JSON with fields: strategy, index, strike, option_type, expiry, quantity, order_type (BUY/SELL).

3. THE **Streamlit App** SHALL determine order_type as BUY when difference > 0 and SELL when difference < 0.

4. THE **Streamlit App** SHALL set quantity as the absolute value of the difference.

5. THE **Streamlit App** SHALL send the serialized order list via the ZeroMQ PUSH socket.

6. THE **Main Application** SHALL receive the serialized order list via the ZeroMQ PULL socket.

7. WHEN receiving orders, THE **Main Application** SHALL deserialize JSON and create OrderObj instances with current timestamp as actual_time and parse_time.

8. THE **Main Application** SHALL add created OrderObj instances to the OrderProcessor's order_queue.

9. THE **Streamlit App** SHALL display a confirmation message after successfully sending orders: "X orders sent for synchronization".

10. THE **Streamlit App** SHALL disable the "Sync Orders" button after sending to prevent duplicate submissions.

### Requirement 10: Manual Single Order Submission

**User Story:** As a trader, I want to manually submit individual orders through the Streamlit interface, so that I can make ad-hoc position adjustments without uploading a CSV file.

#### Acceptance Criteria

1. THE **Streamlit App** SHALL provide a "Single Order" tab with input fields for: Strategy (dropdown), Index (dropdown), Option Type (dropdown CE/PE), Strike (number input), Expiry (date input), Quantity (number input), Order Type (dropdown BUY/SELL).

2. THE **Streamlit App** SHALL populate the Strategy dropdown with strategies from the loaded `config.yaml`.

3. THE **Streamlit App** SHALL populate the Index dropdown with indices from the `index_mappings` section of `config.yaml`.

4. THE **Streamlit App** SHALL validate that Strike is a positive number.

5. THE **Streamlit App** SHALL validate that Quantity is a positive integer.

6. THE **Streamlit App** SHALL validate that Expiry is a valid future date.

7. WHEN the user clicks "Submit Order", THE **Streamlit App** SHALL serialize the order as JSON and send via the ZeroMQ PUSH socket.

8. THE **Streamlit App** SHALL display a confirmation message after successfully sending the order.

9. THE **Main Application** SHALL process manually submitted orders through the same order_queue as sync orders.

### Requirement 11: Order Book Integration with Grouped Orders

**User Story:** As the system, I want to update the order book correctly for both grouped and individual orders, so that position tracking works regardless of adapter configuration.

#### Acceptance Criteria

1. WHEN processing grouped orders, THE **BaseAdapter** SHALL write each individual order in the group to the Order Book separately.

2. THE **BaseAdapter** SHALL write to the Order Book only after receiving HTTP 200 response from the trading platform.

3. THE **BaseAdapter** SHALL use the same Order Book write logic for both grouped and non-grouped order processing paths.

4. THE **BaseAdapter** SHALL include the adapter name in Order Book records for audit purposes.

5. IF a grouped batch partially fails, THE **BaseAdapter** SHALL write only the successfully sent orders to the Order Book.

### Requirement 12: Error Handling and Logging

**User Story:** As a system administrator, I want comprehensive error handling and logging for all order book operations, so that I can troubleshoot issues and maintain system reliability.

#### Acceptance Criteria

1. THE **Order Book System** SHALL log all database errors with error type, SQL statement, and parameters.

2. THE **Order Book System** SHALL retry failed write operations up to 3 times with exponential backoff (100ms, 200ms, 400ms).

3. IF all retry attempts fail, THE **Order Book System** SHALL log a critical error and raise an exception.

4. THE **ZeroMQ Listener** SHALL log all received messages with timestamp and message size.

5. THE **ZeroMQ Listener** SHALL log deserialization errors with the raw message content.

6. THE **Streamlit App** SHALL display user-friendly error messages for all failure scenarios (upload errors, parsing errors, connection errors).

7. THE **Main Application** SHALL log ZeroMQ connection errors and attempt reconnection every 5 seconds.

### Requirement 13: Performance and Scalability

**User Story:** As a system administrator, I want the order book and sync functionality to handle high throughput, so that the system remains responsive under peak load.

#### Acceptance Criteria

1. THE **Order Book System** SHALL support at least 1000 write operations per second.

2. THE **Order Book System** SHALL support at least 5000 read operations per second with concurrent writes.

3. THE **ZeroMQ Communication** SHALL support message throughput of at least 10,000 messages per second.

4. THE **Streamlit App** SHALL process and display position comparisons for up to 10,000 positions within 5 seconds.

5. THE **Main Application** SHALL process received ZeroMQ orders and add them to the queue within 10 milliseconds per order.

### Requirement 14: Data Integrity and Consistency

**User Story:** As a trader, I want to ensure that position data remains accurate and consistent, so that I can trust the system for critical trading decisions.

#### Acceptance Criteria

1. THE **Order Book System** SHALL use database transactions for all write operations to ensure atomicity.

2. THE **Order Book System** SHALL validate that net_quantity does not exceed ±1,000,000 before writing.

3. THE **BaseAdapter** SHALL verify that the order status is SENT before writing to the Order Book.

4. THE **Streamlit App** SHALL validate that uploaded CSV data matches expected format before processing.

5. THE **Main Application** SHALL validate that received ZeroMQ messages contain all required fields before creating OrderObj instances.

6. THE **Order Book System** SHALL maintain referential integrity by validating strategy_tag against loaded configuration.

### Requirement 15: Configuration and Deployment

**User Story:** As a system administrator, I want to configure the order book and sync functionality through existing configuration files, so that deployment is consistent with the current system architecture.

#### Acceptance Criteria

1. THE **Order Book System** SHALL read database file path from `config.json` with key `ORDER_BOOK_DB_PATH` (default: `./order_book.db`).

2. THE **Main Application** SHALL read ZeroMQ bind address from `config.json` with key `ZEROMQ_ADDRESS`.

3. THE **Streamlit App** SHALL read ZeroMQ connect address from environment variable `ZEROMQ_ADDRESS` or default to platform-specific address.

4. THE **Order Book System** SHALL create the database file and tables automatically if they do not exist.

5. THE **Main Application** SHALL validate that the Order Book database is accessible and writable during startup.

6. IF the Order Book database is not accessible, THE **Main Application** SHALL log a critical error and exit with status code 1.
