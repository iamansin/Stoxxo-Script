import json
import os
from typing import Dict, Any, Union
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from enum import Enum
import uuid
from loguru import logger


class OrderStatus(Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"

class OptionType(Enum):
    CE = 1
    PE = 0

class OrderType(Enum):
    BUY = "BUY"
    SELL = "SELL"

class Exchange(Enum):
    NFO = "NFO"
    BFO = "BFO"

class ProductType(Enum):
    MIS = "MIS"
    NRML = "NRML"

class Providers(Enum):
    TRADETRON = "tradetron"
    ALGOTEST = "algotest"

class OrderObj(BaseModel):
    order_id: str
    strategy_tag: str
    symbol : str
    index : str
    strike : str
    quantity : int
    expiry : str
    order_type : OrderType
    exchange : Exchange
    option_type : OptionType
    actual_time : datetime
    parse_time : datetime
    stoxxo_order : str
    product : ProductType = ProductType.NRML
    monthly_expiry : bool = False
    mapped_order : Optional[Dict[str, Any]] = None
    adapter_name : Optional[str] = None
    processing_gap: int  # in milliseconds(parse_time - actual_time)
    sent_time : datetime = None
    pipeline_latency : int = None  # in milliseconds(sent_time - parse_time)
    end_to_end_latency : int = None  # in milliseconds(sent_time - actual_time)
    status : OrderStatus = OrderStatus.PENDING  
    error_message : Optional[str] = None
    retry_count : int = 0

    def __init__(self, **data: Any):
        if 'order_id' not in data:
            data['order_id'] = str(uuid.uuid4())
        super().__init__(**data)

    def update_object(self, update_data: Dict[str, Any]):
        for key, value in update_data.items():
            if hasattr(self, key):
                setattr(self, key, value)
            else: raise AttributeError(f"{key} is not a valid attribute of OrderObj")
        return self

    def get_summary(self) -> Dict[str, Any]:
        return {
            "order_id": self.order_id,
            "index": self.index,
            "strike": self.strike,
            "quantity": self.quantity,
            "expiry": self.expiry,
            "order_type": self.order_type.value,
            "product": self.product.value,
            "option_type": self.option_type.value,  # Convert enum to value
        }
    
    def dump_data_to_log(self, provider : Providers):
        try:
            # Calculate latencies only if sent_time exists and is valid
            if self.sent_time and isinstance(self.sent_time, datetime):
                end_to_end_latency = int((self.sent_time - self.actual_time).total_seconds() * 1000)
                # Calculate application latency (time spent in application processing)
                # Only consider the time between parse_time and sent_time
                time_diff = (self.sent_time - self.parse_time).total_seconds()
                application_latency = int(time_diff * 1000) if time_diff >= 0 else 0
            else:
                logger.warning(f"Sent time is not set or invalid for order {self.order_id}. Latencies will be logged as None.")
                end_to_end_latency = None
                application_latency = None

            info = json.dumps({
                "stoxxo_timestamp": self.actual_time.strftime('%Y-%m-%d %H:%M:%S.%f'),  # Include full microseconds
                "stoxxo_latency": f"{self.processing_gap}ms",
                "receive_timestamp": self.parse_time.strftime('%Y-%m-%d %H:%M:%S.%f'),  # Include full microseconds
                "sent_timestamp": self.sent_time.strftime('%Y-%m-%d %H:%M:%S.%f') if self.sent_time else None,  # Include full microseconds
                "application_latency": f"{application_latency}ms" if application_latency is not None else None,
                "end_to_end_latency": f"{end_to_end_latency}ms" if end_to_end_latency is not None else None,
                "symbol" : self.symbol,
                "stoxxo_order": self.stoxxo_order,
                "strategy" : self.strategy_tag,
                "order_summary": self.get_summary(),
                "mapped_order": self.mapped_order if self.mapped_order else {},
                "order_status": self.status.value,
                "error_message": self.error_message if self.error_message else 'None'
            })
            # Log to provider-specific file without console output
            if provider == Providers.TRADETRON:
                logger.bind(tradetron=True, console=False).info(info)
            elif provider == Providers.ALGOTEST:
                logger.bind(algotest=True, console=False).info(info)

            # Log to general order file with console output
            logger.bind(order=True, console=False).info(info)
            return 
        
        except Exception as e:
            logger.error(f"Error while logging order data: {e}")
            return

