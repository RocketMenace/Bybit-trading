from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class Side(str, Enum):
    BID = "BID"
    ASK = "ASK"
    BUY = "Buy"
    SELL = "Sell"


class MarketData(BaseModel):
    model_config = ConfigDict(json_encoders={datetime: lambda v: v.isoformat()})
    timestamp: datetime = Field(..., description="Timestamp with millisecond precision")
    symbol: str = Field(..., description="Trading symbol (e.g., ETHUSDT)")


class OrderBookUpdate(MarketData):
    update_id: int = Field(..., description="Unique update identifier")
    price: float = Field(..., description="Price level")
    side: Side = Field(..., description="Order side (BID/ASK)")
    volume: float = Field(..., description="Volume at price level")
    prev_price: float | None = Field(None, description="Previous price for comparison")
    price_change: float | None = Field(None, description="Price change from previous")


class TradeData(MarketData):
    trade_id: str = Field(..., description="Unique trade identifier")
    price: float = Field(..., description="Trade execution price")
    quantity: float = Field(..., description="Trade quantity")
    side: Side = Field(..., description="Trade side (Buy/Sell)")


class CandleData(MarketData):
    open: float = Field(..., description="Opening price")
    high: float = Field(..., description="Highest price")
    low: float = Field(..., description="Lowest price")
    close: float = Field(..., description="Closing price")
    volume: float = Field(..., description="Trading volume")
    interval: str = Field(..., description="Time interval (e.g., '1' for 1 minute")


class PriceChange(MarketData):
    price: float = Field(..., description="Current price")
    price_change_5min: float = Field(..., description="Price change over 5 minutes")
    avg_price_change_5min: float = Field(
        ...,
        description="Average price change over 5 minutes",
    )


class OrderBookSnapshot(BaseModel):
    model_config = ConfigDict(json_encoders={datetime: lambda v: v.isoformat()})
    symbol: str = Field(..., description="Trading symbol")
    timestamp: datetime = Field(..., description="Snapshot timestamp")
    bids: dict[float, float] = Field(..., description="Bid levels: price -> volume")
    asks: dict[float, float] = Field(..., description="Ask levels: price -> volume")
    update_id: int = Field(..., description="Last update ID")


class LargeOrder(BaseModel):
    model_config = ConfigDict(json_encoders={datetime: lambda v: v.isoformat()})
    symbol: str = Field(..., description="Trading symbol")
    timestamp: datetime = Field(..., description="Detection timestamp")
    price: float = Field(..., description="Order price")
    volume: float = Field(..., description="Order volume")
    side: Side = Field(..., description="Order side")
    threshold: float = Field(
        ...,
        description="Volume threshold that triggered detection",
    )
