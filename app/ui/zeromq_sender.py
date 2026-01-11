"""
ZeroMQ Sender for Streamlit App

This module provides async ZeroMQ PUSH socket functionality for sending orders
from the Streamlit configuration manager to the main Order Processing application.

Supports:
- Platform-specific addressing (TCP for Windows, IPC for Linux)
- Batch order sending
- Single order sending
- Timeout handling (5 seconds)
- Connection retry with exponential backoff
- Proper resource cleanup
"""

import asyncio
import json
import platform
from datetime import datetime
from typing import Dict, List, Optional, Any
from loguru import logger
import zmq
import zmq.asyncio


class ZeroMQSenderError(Exception):
    """Base exception for ZeroMQ sender errors"""
    pass


class ConnectionError(ZeroMQSenderError):
    """Failed to establish connection"""
    pass


class SendError(ZeroMQSenderError):
    """Failed to send message"""
    pass


class ZeroMQSender:
    """
    Async ZeroMQ sender for pushing orders to the main application.
    
    Uses PUSH socket pattern for one-way messaging.
    Implements platform-specific addressing and retry logic.
    """
    
    def __init__(self, address: Optional[str] = None, timeout: int = 5000):
        """
        Initialize ZeroMQ sender.
        
        Args:
            address: ZeroMQ address to connect to. If None, uses platform-specific default.
            timeout: Send timeout in milliseconds (default: 5000ms)
        """
        self.address = address or self._get_default_address()
        self.timeout = timeout
        self.context: Optional[zmq.asyncio.Context] = None
        self.socket: Optional[zmq.asyncio.Socket] = None
        self._connected = False
        
        logger.info(f"ZeroMQSender initialized with address: {self.address}")
    
    @staticmethod
    def _get_default_address() -> str:
        """
        Get platform-specific default ZeroMQ address.
        
        Returns:
            TCP address for Windows, IPC address for Linux/Mac
        """
        if platform.system() == "Windows":
            return "tcp://127.0.0.1:5555"
        else:
            return "ipc:///tmp/order_processor.ipc"
    
    async def _connect(self) -> None:
        """
        Establish ZeroMQ connection with retry logic.
        
        Raises:
            ConnectionError: If connection fails after all retries
        """
        max_retries = 3
        retry_delay = 0.1  # Start with 100ms
        
        for attempt in range(max_retries):
            try:
                if self.context is None:
                    self.context = zmq.asyncio.Context()
                
                if self.socket is None:
                    self.socket = self.context.socket(zmq.PUSH)
                    self.socket.setsockopt(zmq.SNDTIMEO, self.timeout)
                    self.socket.setsockopt(zmq.LINGER, 1000)  # 1 second linger
                    self.socket.connect(self.address)
                
                self._connected = True
                logger.info(f"Connected to ZeroMQ at {self.address}")
                return
                
            except zmq.ZMQError as e:
                logger.warning(
                    f"Connection attempt {attempt + 1}/{max_retries} failed: {e}"
                )
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    error_msg = f"Failed to connect to {self.address} after {max_retries} attempts"
                    logger.error(error_msg)
                    raise ConnectionError(error_msg) from e
    
    async def send_orders(self, orders: List[Dict[str, Any]]) -> bool:
        """
        Send batch of orders for position synchronization.
        
        Args:
            orders: List of order dictionaries with fields:
                   - strategy: Strategy tag
                   - index: Index name
                   - strike: Strike price
                   - option_type: CE or PE
                   - expiry: Expiry date
                   - quantity: Order quantity
                   - order_type: BUY or SELL
                   
        Returns:
            True if send successful, False otherwise
            
        Raises:
            SendError: If send operation fails after retries
        """
        if not orders:
            logger.warning("send_orders called with empty order list")
            return False
        
        message = {
            "type": "sync",
            "timestamp": datetime.now().isoformat(),
            "orders": orders
        }
        
        logger.info(f"Sending batch of {len(orders)} orders for synchronization")
        return await self._send_message(message)
    
    async def send_single_order(self, order: Dict[str, Any]) -> bool:
        """
        Send single order for manual submission.
        
        Args:
            order: Order dictionary with fields:
                  - strategy: Strategy tag
                  - index: Index name
                  - strike: Strike price
                  - option_type: CE or PE
                  - expiry: Expiry date
                  - quantity: Order quantity
                  - order_type: BUY or SELL
                  
        Returns:
            True if send successful, False otherwise
            
        Raises:
            SendError: If send operation fails after retries
        """
        message = {
            "type": "single",
            "timestamp": datetime.now().isoformat(),
            "orders": [order]
        }
        
        logger.info(f"Sending single order: {order.get('strategy')} {order.get('symbol', 'N/A')}")
        return await self._send_message(message)
    
    async def _send_message(self, message: Dict[str, Any]) -> bool:
        """
        Send message with retry logic and timeout handling.
        
        Args:
            message: Message dictionary to send
            
        Returns:
            True if send successful, False otherwise
            
        Raises:
            SendError: If send operation fails after retries
        """
        # Ensure connection
        if not self._connected:
            await self._connect()
        
        max_retries = 3
        retry_delay = 0.1  # Start with 100ms
        
        for attempt in range(max_retries):
            try:
                # Serialize message to JSON
                json_message = json.dumps(message)
                message_bytes = json_message.encode('utf-8')
                
                # Send with timeout
                await asyncio.wait_for(
                    self.socket.send(message_bytes),
                    timeout=self.timeout / 1000.0  # Convert ms to seconds
                )
                
                logger.info(
                    f"Successfully sent message (type: {message['type']}, "
                    f"orders: {len(message['orders'])}, size: {len(message_bytes)} bytes)"
                )
                return True
                
            except asyncio.TimeoutError:
                logger.warning(
                    f"Send timeout on attempt {attempt + 1}/{max_retries} "
                    f"(timeout: {self.timeout}ms)"
                )
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    error_msg = f"Send operation timed out after {max_retries} attempts"
                    logger.error(error_msg)
                    raise SendError(error_msg)
                    
            except zmq.ZMQError as e:
                logger.error(
                    f"ZeroMQ error on attempt {attempt + 1}/{max_retries}: {e}"
                )
                
                # Try to reconnect
                self._connected = False
                self.socket = None
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                    await self._connect()
                else:
                    error_msg = f"Failed to send message after {max_retries} attempts"
                    logger.error(error_msg)
                    raise SendError(error_msg) from e
                    
            except Exception as e:
                logger.error(f"Unexpected error during send: {e}")
                raise SendError(f"Unexpected error: {e}") from e
        
        return False
    
    def close(self) -> None:
        """
        Close ZeroMQ socket and cleanup resources.
        
        Should be called when sender is no longer needed.
        """
        try:
            if self.socket is not None:
                self.socket.close()
                self.socket = None
                logger.info("ZeroMQ socket closed")
            
            if self.context is not None:
                self.context.term()
                self.context = None
                logger.info("ZeroMQ context terminated")
            
            self._connected = False
            
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
    
    def __enter__(self):
        """Context manager entry (sync not supported)"""
        raise NotImplementedError("Use 'async with' for async context manager")
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit (sync not supported)"""
        pass
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self._connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        self.close()
        return False
