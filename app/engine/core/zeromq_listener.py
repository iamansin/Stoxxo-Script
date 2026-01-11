"""
ZeroMQ Listener for receiving orders from Streamlit app.

This module implements inter-process communication between the Streamlit
configuration manager and the main order processing application using ZeroMQ.
"""

import asyncio
import json
import platform
from datetime import datetime
from typing import Dict, Any, List, Optional
from loguru import logger

try:
    import zmq
    import zmq.asyncio
except ImportError:
    logger.error("pyzmq not installed. Install with: pip install pyzmq")
    raise


import sys
from pathlib import Path

# Fix import path
_current_file = Path(__file__).resolve()
_app_root = _current_file.parent.parent.parent.parent
if str(_app_root) not in sys.path:
    sys.path.insert(0, str(_app_root))

from app.engine.core.models import OrderObj, OrderType, Exchange, OptionType, ProductType, OrderStatus
from app.engine.core.order_processor import OrderProcessor
from app.engine.core.config import Config


class ZeroMQError(Exception):
    """Base exception for ZeroMQ errors"""
    pass


class ConnectionError(ZeroMQError):
    """Failed to establish connection"""
    pass


class DeserializationError(ZeroMQError):
    """Failed to deserialize message"""
    pass


class ZeroMQListener:
    """
    Async listener for incoming orders from Streamlit app.
    
    Implements a ZeroMQ PULL socket that receives order messages,
    deserializes them, creates OrderObj instances, and adds them
    to the OrderProcessor's queue.
    """
    
    def __init__(
        self,
        order_processor: OrderProcessor,
        config: Config
    ):
        """
        Initialize ZeroMQ listener.
        
        Args:
            order_processor: OrderProcessor instance to add orders to
            config: System configuration
        """
        self.order_processor = order_processor
        self.config = config
        self.context: Optional[zmq.asyncio.Context] = None
        self.socket: Optional[zmq.asyncio.Socket] = None
        self.running = False
        self.listen_task: Optional[asyncio.Task] = None
        
        # Platform-specific address
        self.address = self._get_platform_address()
        
        logger.info(f"ZeroMQ Listener initialized for address: {self.address}")
    
    def _get_platform_address(self) -> str:
        """
        Get platform-specific ZeroMQ address.
        
        Returns:
            str: ZeroMQ address (TCP for Windows, IPC for Linux)
        """
        # Check if address is configured in config
        if hasattr(self.config, 'ZEROMQ_ADDRESS') and self.config.ZEROMQ_ADDRESS:
            return self.config.ZEROMQ_ADDRESS
        
        # Default platform-specific addresses
        if platform.system() == "Windows":
            return "tcp://127.0.0.1:5555"
        else:
            return "ipc:///tmp/order_processor.ipc"
    
    async def start(self) -> None:
        """
        Start the ZeroMQ listener and bind PULL socket.
        
        Raises:
            ConnectionError: If socket binding fails
        """
        try:
            # Create ZeroMQ context
            self.context = zmq.asyncio.Context()
            
            # Create PULL socket
            self.socket = self.context.socket(zmq.PULL)
            
            # Set socket options
            self.socket.setsockopt(zmq.RCVTIMEO, 1000)  # 1 second timeout
            self.socket.setsockopt(zmq.LINGER, 0)  # Don't wait on close
            
            # Bind to address
            self.socket.bind(self.address)
            
            self.running = True
            
            logger.info(f"ZeroMQ listener bound to {self.address}")
            
            # Start listening as background task
            self.listen_task = asyncio.create_task(self.listen())
            
        except zmq.ZMQError as e:
            error_msg = f"Failed to bind ZeroMQ socket to {self.address}: {e}"
            logger.error(error_msg)
            raise ConnectionError(error_msg) from e
        except Exception as e:
            error_msg = f"Unexpected error starting ZeroMQ listener: {e}"
            logger.error(error_msg)
            raise ConnectionError(error_msg) from e
    
    async def listen(self) -> None:
        """
        Main listen loop for receiving messages.
        
        Runs as a background task, continuously receiving and processing
        messages until stopped.
        """
        logger.info("ZeroMQ listener started")
        
        while self.running:
            try:
                # Receive message with timeout
                try:
                    message = await self.socket.recv()
                    
                    # Log received message
                    logger.info(f"Received ZeroMQ message: {len(message)} bytes")
                    
                    # Process the message
                    await self._process_message(message)
                    
                except zmq.Again:
                    # Timeout - continue loop to check self.running
                    await asyncio.sleep(0.1)
                    continue
                    
            except asyncio.CancelledError:
                logger.info("ZeroMQ listener cancelled")
                break
            except Exception as e:
                logger.error(f"Error in ZeroMQ listen loop: {e}")
                await asyncio.sleep(1)  # Brief pause before retry
        
        logger.info("ZeroMQ listener stopped")
    
    async def _process_message(self, message: bytes) -> None:
        """
        Deserialize message and create OrderObj instances.
        
        Args:
            message: Raw message bytes from ZeroMQ
            
        Raises:
            DeserializationError: If message cannot be deserialized
        """
        try:
            # Deserialize JSON
            try:
                data = json.loads(message.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                error_msg = f"Failed to deserialize message: {e}"
                logger.error(f"{error_msg}. Raw message: {message[:200]}")
                raise DeserializationError(error_msg) from e
            
            # Validate message structure
            if not isinstance(data, dict):
                raise DeserializationError(f"Message must be a dict, got {type(data)}")
            
            if 'orders' not in data:
                raise DeserializationError("Message missing 'orders' field")
            
            orders = data['orders']
            if not isinstance(orders, list):
                raise DeserializationError(f"'orders' must be a list, got {type(orders)}")
            
            message_type = data.get('type', 'unknown')
            timestamp = data.get('timestamp', datetime.now().isoformat())
            
            logger.info(
                f"Processing {len(orders)} orders from message "
                f"(type: {message_type}, timestamp: {timestamp})"
            )
            
            # Create OrderObj instances
            order_objects = []
            for idx, order_data in enumerate(orders):
                try:
                    order_obj = self._create_order_obj(order_data)
                    order_objects.append(order_obj)
                except Exception as e:
                    logger.error(f"Failed to create OrderObj for order {idx}: {e}")
                    logger.debug(f"Order data: {order_data}")
                    # Continue processing other orders
            
            if not order_objects:
                logger.warning("No valid orders created from message")
                return
            
            # Add orders to OrderProcessor queue
            await self.order_processor.add_order(order_objects)
            
            logger.info(f"Successfully added {len(order_objects)} orders to queue")
            
        except DeserializationError:
            # Already logged, re-raise
            raise
        except Exception as e:
            error_msg = f"Unexpected error processing message: {e}"
            logger.error(error_msg)
            raise DeserializationError(error_msg) from e
    
    def _create_order_obj(self, order_data: Dict[str, Any]) -> OrderObj:
        """
        Create OrderObj instance from order data.
        
        Args:
            order_data: Dictionary containing order fields
            
        Returns:
            OrderObj: Created order object
            
        Raises:
            ValueError: If required fields are missing or invalid
        """
        # Validate required fields
        required_fields = [
            'strategy', 'index', 'strike', 'option_type',
            'expiry', 'quantity', 'order_type'
        ]
        
        missing_fields = [f for f in required_fields if f not in order_data]
        if missing_fields:
            raise ValueError(f"Missing required fields: {missing_fields}")
        
        # Parse enums
        try:
            order_type = OrderType[order_data['order_type'].upper()]
        except (KeyError, AttributeError) as e:
            raise ValueError(f"Invalid order_type: {order_data.get('order_type')}") from e
        
        try:
            option_type = OptionType[order_data['option_type'].upper()]
        except (KeyError, AttributeError) as e:
            raise ValueError(f"Invalid option_type: {order_data.get('option_type')}") from e
        
        # Parse exchange (default to NFO)
        exchange_str = order_data.get('exchange', 'NFO').upper()
        try:
            exchange = Exchange[exchange_str]
        except KeyError:
            logger.warning(f"Invalid exchange '{exchange_str}', defaulting to NFO")
            exchange = Exchange.NFO
        
        # Parse product (default to NRML)
        product_str = order_data.get('product', 'NRML').upper()
        try:
            product = ProductType[product_str]
        except KeyError:
            logger.warning(f"Invalid product '{product_str}', defaulting to NRML")
            product = ProductType.NRML
        
        # Create timestamps
        current_time = datetime.now()
        
        # Build stoxxo_order string (for compatibility)
        stoxxo_order = (
            f"{order_data['index']},{order_data['strike']},"
            f"{order_data['option_type']},{order_data['expiry']},"
            f"{order_data['order_type']},{order_data['quantity']}"
        )
        
        # Build symbol string (e.g., "NIFTY 24500 CE 28NOV2024")
        symbol = (
            f"{order_data['index']} {order_data['strike']} "
            f"{order_data['option_type']} {order_data['expiry']}"
        )
        
        # Create OrderObj
        order_obj = OrderObj(
            strategy_tag=order_data['strategy'],
            symbol=symbol,
            index=order_data['index'],
            strike=str(order_data['strike']),
            quantity=int(order_data['quantity']),
            expiry=order_data['expiry'],
            order_type=order_type,
            exchange=exchange,
            option_type=option_type,
            product=product,
            actual_time=current_time,
            parse_time=current_time,
            stoxxo_order=stoxxo_order,
            processing_gap=0,  # No gap for ZeroMQ orders
            status=OrderStatus.PENDING
        )
        
        logger.debug(
            f"Created OrderObj: {order_obj.strategy_tag} "
            f"{order_obj.index} {order_obj.strike} "
            f"{order_obj.option_type.name} {order_obj.order_type.name}"
        )
        
        return order_obj
    
    async def stop(self) -> None:
        """
        Stop the listener and close socket gracefully.
        """
        logger.info("Stopping ZeroMQ listener...")
        
        self.running = False
        
        # Wait for listen task to complete
        if self.listen_task and not self.listen_task.done():
            try:
                await asyncio.wait_for(self.listen_task, timeout=5.0)
            except asyncio.TimeoutError:
                logger.warning("Listen task did not complete in time, cancelling")
                self.listen_task.cancel()
                try:
                    await self.listen_task
                except asyncio.CancelledError:
                    pass
        
        # Close socket
        if self.socket:
            try:
                self.socket.close()
                logger.info("ZeroMQ socket closed")
            except Exception as e:
                logger.error(f"Error closing socket: {e}")
        
        # Terminate context
        if self.context:
            try:
                self.context.term()
                logger.info("ZeroMQ context terminated")
            except Exception as e:
                logger.error(f"Error terminating context: {e}")
        
        logger.info("ZeroMQ listener stopped successfully")
