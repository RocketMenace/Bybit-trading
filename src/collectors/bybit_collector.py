"""Bybit-specific data collectors implementation."""

import time
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime, timezone
import logging
from pybit.unified_trading import HTTP
from pybit.unified_trading import WebSocket

from .base_collector import DataCollector
from ..models.market_data import (
    CandleData,
    TradeData,
    OrderBookSnapshot,
    OrderBookUpdate,
    Side,
)
from ..config.settings import settings


class BybitDataCollector(DataCollector):
    """Base Bybit data collector with common functionality."""

    def __init__(self, symbol: str, logger: logging.Logger | None = None):
        """Initialize Bybit data collector.

        Args:
            symbol: Trading symbol (e.g., ETHUSDT)
            logger: Optional logger instance
        """
        super().__init__(symbol, logger)
        self.settings = settings
        self.session = HTTP(
            testnet=False,
            api_key="",  # Public endpoints don't require API key
            api_secret="",
        )
        self._last_request_time = 0.0
        self._request_count = 0
        self._rate_limit_reset_time = 0.0

    def _handle_rate_limit(self) -> None:
        """Handle rate limiting by adding delays when necessary."""
        current_time = time.time()

        # Reset counter if period has passed
        if current_time >= self._rate_limit_reset_time:
            self._request_count = 0
            self._rate_limit_reset_time = current_time + self.settings.rate_limit_period

        # Check if we need to wait
        if self._request_count >= self.settings.rate_limit_requests:
            wait_time = self._rate_limit_reset_time - current_time
            if wait_time > 0:
                self.logger.warning(
                    f"Rate limit reached, waiting {wait_time:.2f} seconds",
                )
                time.sleep(wait_time)
                self._request_count = 0
                self._rate_limit_reset_time = (
                    time.time() + self.settings.rate_limit_period
                )

        # Add minimum delay between requests
        time_since_last = current_time - self._last_request_time
        min_delay = 0.1  # 100ms minimum delay
        if time_since_last < min_delay:
            time.sleep(min_delay - time_since_last)

        self._last_request_time = time.time()
        self._request_count += 1

    def _parse_timestamp(self, timestamp_input) -> datetime:
        """Parse timestamp input to datetime object.

        Args:
            timestamp_input: Timestamp from API (can be str, int, or float)

        Returns:
            datetime object with timezone info
        """
        try:
            # Convert to string if it's a number
            if isinstance(timestamp_input, (int, float)):
                timestamp_str = str(int(timestamp_input))
            else:
                timestamp_str = str(timestamp_input)

            # Handle Unix timestamp in milliseconds
            if timestamp_str.isdigit() and len(timestamp_str) == 13:
                # Unix timestamp in milliseconds
                timestamp_ms = int(timestamp_str)
                return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
            elif timestamp_str.isdigit() and len(timestamp_str) == 10:
                # Unix timestamp in seconds
                timestamp_s = int(timestamp_str)
                return datetime.fromtimestamp(timestamp_s, tz=timezone.utc)
            else:
                # Handle ISO format strings
                if timestamp_str.endswith("Z"):
                    timestamp_str = timestamp_str[:-1] + "+00:00"
                return datetime.fromisoformat(timestamp_str)
        except (ValueError, TypeError):
            # Fallback to current time if parsing fails
            self.logger.warning(f"Failed to parse timestamp: {timestamp_input}")
            return datetime.now(timezone.utc)


class BybitHistoricalCollector(BybitDataCollector):
    """Bybit historical data collector."""

    def fetch_historical_data(
        self,
        interval: str = "1",
        limit: int = 240,
    ) -> List[CandleData]:
        """Fetch historical candlestick data.

        Args:
            interval: Time interval (e.g., "1" for 1 minute)
            limit: Number of candles to fetch

        Returns:
            List of CandleData objects
        """
        self._handle_rate_limit()

        try:
            response = self.session.get_kline(
                category=self.settings.category,
                symbol=self.symbol,
                interval=interval,
                limit=limit,
            )

            if response["retCode"] != 0:
                raise Exception(f"API error: {response['retMsg']}")

            candles = []
            for item in response["result"]["list"]:
                candle = CandleData(
                    timestamp=self._parse_timestamp(item[0]),
                    symbol=self.symbol,
                    open=float(item[1]),
                    high=float(item[2]),
                    low=float(item[3]),
                    close=float(item[4]),
                    volume=float(item[5]),
                    interval=interval,
                )
                candles.append(candle)

            self.logger.info(
                f"Fetched {len(candles)} historical candles for {self.symbol}",
            )
            return candles

        except Exception as e:
            self.logger.error(f"Error fetching historical data for {self.symbol}: {e}")
            return []

    def fetch_recent_trades(self, limit: int = 500) -> List[TradeData]:
        """Fetch recent trade data.

        Args:
            limit: Number of trades to fetch

        Returns:
            List of TradeData objects
        """
        self._handle_rate_limit()

        try:
            response = self.session.get_public_trade_history(
                category=self.settings.category,
                symbol=self.symbol,
                limit=limit,
            )

            if response["retCode"] != 0:
                raise Exception(f"API error: {response['retMsg']}")

            trades = []
            for item in response["result"]["list"]:
                trade = TradeData(
                    timestamp=self._parse_timestamp(item["time"]),
                    symbol=self.symbol,
                    trade_id=item["execId"],
                    price=float(item["price"]),
                    quantity=float(item["size"]),
                    side=Side.BUY if item["side"] == "Buy" else Side.SELL,
                )
                trades.append(trade)

            self.logger.info(f"Fetched {len(trades)} recent trades for {self.symbol}")
            return trades

        except Exception as e:
            self.logger.error(f"Error fetching recent trades for {self.symbol}: {e}")
            return []

    def get_orderbook_snapshot(self, depth: int = 50) -> OrderBookSnapshot:
        """Get current order book snapshot.

        Args:
            depth: Number of levels to fetch

        Returns:
            OrderBookSnapshot object
        """
        self._handle_rate_limit()

        try:
            response = self.session.get_orderbook(
                category=self.settings.category,
                symbol=self.symbol,
                limit=depth,
            )

            if response["retCode"] != 0:
                raise Exception(f"API error: {response['retMsg']}")

            result = response["result"]
            bids = {float(item[0]): float(item[1]) for item in result["b"]}
            asks = {float(item[0]): float(item[1]) for item in result["a"]}

            snapshot = OrderBookSnapshot(
                symbol=self.symbol,
                timestamp=self._parse_timestamp(result["ts"]),
                bids=bids,
                asks=asks,
                update_id=int(result["u"]),
            )

            self.logger.info(f"Fetched order book snapshot for {self.symbol}")
            return snapshot

        except Exception as e:
            self.logger.error(
                f"Error fetching order book snapshot for {self.symbol}: {e}",
            )
            return OrderBookSnapshot(
                symbol=self.symbol,
                timestamp=datetime.now(timezone.utc),
                bids={},
                asks={},
                update_id=0,
            )

    def start_realtime_stream(self) -> None:
        """Start real-time data streaming (not implemented in historical collector)."""
        self.logger.warning("Real-time streaming not available in historical collector")

    def stop_realtime_stream(self) -> None:
        """Stop real-time data streaming (not implemented in historical collector)."""
        self.logger.warning("Real-time streaming not available in historical collector")

    def _fetch_historical_data(
        self,
        interval: str = "1",
        limit: int = 240,
    ) -> List[CandleData]:
        """Private method to fetch historical data."""
        return self.fetch_historical_data(interval, limit)

    def _fetch_recent_trades(self, limit: int = 500) -> List[TradeData]:
        """Private method to fetch recent trades."""
        return self.fetch_recent_trades(limit)

    def _get_orderbook_snapshot(self, depth: int = 50) -> OrderBookSnapshot:
        """Private method to get order book snapshot."""
        return self.get_orderbook_snapshot(depth)


class BybitRealtimeCollector(BybitDataCollector):
    """Bybit real-time data collector with WebSocket support."""

    def __init__(self, symbol: str, logger: logging.Logger | None = None):
        """Initialize real-time collector.

        Args:
            symbol: Trading symbol (e.g., ETHUSDT)
            logger: Optional logger instance
        """
        super().__init__(symbol, logger)
        self.ws: Optional[WebSocket] = None
        self._callbacks: Dict[str, List[Callable]] = {}

    def add_callback(self, event_type: str, callback) -> None:
        """Add callback for specific event type.

        Args:
            event_type: Type of event (e.g., 'orderbook', 'trade')
            callback: Callback function to execute
        """
        if event_type not in self._callbacks:
            self._callbacks[event_type] = []
        self._callbacks[event_type].append(callback)

    def _handle_message(self, message) -> None:
        """Handle incoming WebSocket message.

        Args:
            message: WebSocket message data (can be dict or string)
        """
        try:
            # Handle both dict and string messages
            if isinstance(message, str):
                # If message is a string, try to parse it as JSON
                import json

                try:
                    message = json.loads(message)
                except json.JSONDecodeError:
                    self.logger.warning(f"Received non-JSON string message: {message}")
                    return
            elif not isinstance(message, dict):
                self.logger.warning(
                    f"Received unexpected message type: {type(message)}",
                )
                return

            topic = message.get("topic", "")
            data = message.get("data", {})

            if "orderbook" in topic:
                self._handle_orderbook_update(data)
            elif "publicTrade" in topic:
                self._handle_trade_update(data)

        except Exception as e:
            self.logger.error(f"Error handling WebSocket message: {e}")
            self.logger.debug(
                f"Message type: {type(message)}, Message content: {message}",
            )

    def _handle_orderbook_update(self, data) -> None:
        """Handle order book update.

        Args:
            data: Order book update data
        """
        try:
            # Check if data is in expected format
            if not isinstance(data, (list, dict)):
                self.logger.warning(f"Unexpected order book data type: {type(data)}")
                self.logger.debug(f"Order book data content: {data}")
                return

            # Handle different data formats
            if isinstance(data, dict):
                # If data is a dict, it might be a single update
                data = [data]
            elif not isinstance(data, list):
                self.logger.warning(
                    f"Order book data is not a list or dict: {type(data)}",
                )
                return

            for item in data:
                if not isinstance(item, dict):
                    self.logger.warning(f"Order book item is not a dict: {type(item)}")
                    continue

                # Check if required fields exist
                if not all(key in item for key in ["ts", "u", "p", "s", "v"]):
                    self.logger.warning(
                        f"Missing required fields in order book item: {list(item.keys())}",
                    )
                    continue

                update = OrderBookUpdate(
                    timestamp=self._parse_timestamp(item["ts"]),
                    symbol=self.symbol,
                    update_id=int(item["u"]),
                    price=float(item["p"]),
                    side=Side.BID if item["s"] == "Buy" else Side.ASK,
                    volume=float(item["v"]),
                    prev_price=None,
                    price_change=None,
                )

                # Notify callbacks
                for callback in self._callbacks.get("orderbook", []):
                    callback(update)

        except Exception as e:
            self.logger.error(f"Error handling order book update: {e}")
            self.logger.debug(f"Data type: {type(data)}, Data content: {data}")

    def _handle_trade_update(self, data: Any) -> None:
        """Handle trade update.

        Args:
            data: Trade update data
        """
        try:
            # Handle both dict and list data
            if isinstance(data, dict):
                data = [data]
            elif not isinstance(data, list):
                self.logger.warning(f"Trade data is not a list or dict: {type(data)}")
                return

            for item in data:
                if not isinstance(item, dict):
                    self.logger.warning(f"Trade item is not a dict: {type(item)}")
                    continue

                # Check if required fields exist
                if not all(key in item for key in ["T", "i", "p", "v", "S"]):
                    self.logger.warning(
                        f"Missing required fields in trade item: {list(item.keys())}",
                    )
                    continue

                trade = TradeData(
                    timestamp=self._parse_timestamp(item["T"]),
                    symbol=self.symbol,
                    trade_id=item["i"],
                    price=float(item["p"]),
                    quantity=float(item["v"]),
                    side=Side.BUY if item["S"] == "Buy" else Side.SELL,
                )

                # Notify callbacks
                for callback in self._callbacks.get("trade", []):
                    callback(trade)

        except Exception as e:
            self.logger.error(f"Error handling trade update: {e}")

    def start_realtime_stream(self) -> None:
        """Start real-time data streaming."""
        try:
            self.ws = WebSocket(testnet=False, channel_type="spot")

            # Subscribe to order book updates
            if self.ws:
                self.ws.orderbook_stream(
                    depth=25,
                    symbol=self.symbol,
                    callback=self._handle_message,
                )

            # Subscribe to trade updates
            if self.ws:
                self.ws.trade_stream(symbol=self.symbol, callback=self._handle_message)

            self.is_running = True
            self.logger.info(f"Started real-time stream for {self.symbol}")

        except Exception as e:
            self.logger.error(f"Error starting real-time stream for {self.symbol}: {e}")
            self.is_running = False

    def stop_realtime_stream(self) -> None:
        """Stop real-time data streaming."""
        try:
            if self.ws:
                self.ws.exit()
                self.ws = None
            self.is_running = False
            self.logger.info(f"Stopped real-time stream for {self.symbol}")

        except Exception as e:
            self.logger.error(f"Error stopping real-time stream for {self.symbol}: {e}")

    def fetch_historical_data(
        self,
        interval: str = "1",
        limit: int = 240,
    ) -> List[CandleData]:
        """Fetch historical data using parent class method."""
        return self._fetch_historical_data(interval, limit)

    def fetch_recent_trades(self, limit: int = 500) -> List[TradeData]:
        """Fetch recent trades using parent class method."""
        return self._fetch_recent_trades(limit)

    def get_orderbook_snapshot(self, depth: int = 50) -> OrderBookSnapshot:
        """Get order book snapshot using parent class method."""
        return self._get_orderbook_snapshot(depth)

    def _fetch_historical_data(
        self,
        interval: str = "1",
        limit: int = 240,
    ) -> List[CandleData]:
        """Private method to fetch historical data."""
        # Create a temporary historical collector to fetch data
        from .bybit_collector import BybitHistoricalCollector

        temp_collector = BybitHistoricalCollector(self.symbol, self.logger)
        return temp_collector.fetch_historical_data(interval, limit)

    def _fetch_recent_trades(self, limit: int = 500) -> List[TradeData]:
        """Private method to fetch recent trades."""
        # Create a temporary historical collector to fetch data
        from .bybit_collector import BybitHistoricalCollector

        temp_collector = BybitHistoricalCollector(self.symbol, self.logger)
        return temp_collector.fetch_recent_trades(limit)

    def _get_orderbook_snapshot(self, depth: int = 50) -> OrderBookSnapshot:
        """Private method to get order book snapshot."""
        # Create a temporary historical collector to fetch data
        from .bybit_collector import BybitHistoricalCollector

        temp_collector = BybitHistoricalCollector(self.symbol, self.logger)
        return temp_collector.get_orderbook_snapshot(depth)
