import time
import logging
import threading
from typing import Callable, Any, Dict, List, Optional

from pybit.unified_trading import WebSocket

from ..config.settings import settings


class WebSocketManager:
    def __init__(self, logger: logging.Logger | None = None):
        self.logger = logger or logging.getLogger(__name__)
        self.settings = settings
        self.ws: Optional[WebSocket] = None
        self.is_running = False
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = self.settings.websocket_reconnect_attempts
        self.reconnect_delay = self.settings.websocket_reconnect_delay
        self.subscriptions: Dict[str, List[str]] = {}
        self.callbacks: Dict[str, List[Callable]] = {}
        self._lock = threading.Lock()
        self._reconnect_thread: Optional[threading.Thread] = None

    def add_callback(self, event_type: str, callback: Callable) -> None:
        with self._lock:
            if event_type not in self.callbacks:
                self.callbacks[event_type] = []
            self.callbacks[event_type].append(callback)

    def remove_callback(self, event_type: str, callback: Callable) -> None:
        with self._lock:
            if event_type in self.callbacks:
                try:
                    self.callbacks[event_type].remove(callback)
                except ValueError:
                    pass

    def _notify_callbacks(self, event_type: str, data: Any) -> None:
        with self._lock:
            callbacks = self.callbacks.get(event_type, [])

        for callback in callbacks:
            try:
                callback(data)
            except Exception as e:
                self.logger.error(f"Error in callback for {event_type}: {e}")

    def _handle_message(self, message) -> None:
        try:
            if isinstance(message, str):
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
                self._notify_callbacks("orderbook", data)
            elif "publicTrade" in topic:
                self._notify_callbacks("trade", data)
            elif "kline" in topic:
                self._notify_callbacks("kline", data)
            else:
                self.logger.debug(f"Unhandled message topic: {topic}")

        except Exception as e:
            self.logger.error(f"Error handling WebSocket message: {e}")
            self.logger.debug(
                f"Message type: {type(message)}, Message content: {message}",
            )

    def _handle_error(self, error: Exception) -> None:
        self.logger.error(f"WebSocket error: {error}")
        self._schedule_reconnect()

    def _schedule_reconnect(self) -> None:
        if self.reconnect_attempts < self.max_reconnect_attempts:
            self.reconnect_attempts += 1
            delay = self.reconnect_delay * (
                2 ** (self.reconnect_attempts - 1)
            )  # Exponential backoff

            self.logger.info(
                f"Scheduling reconnection attempt {self.reconnect_attempts} in {delay:.1f} seconds",
            )

            if self._reconnect_thread and self._reconnect_thread.is_alive():
                return

            self._reconnect_thread = threading.Thread(
                target=self._reconnect_worker,
                args=(delay,),
                daemon=True,
            )
            if self._reconnect_thread:
                self._reconnect_thread.start()
        else:
            self.logger.error(
                "Max reconnection attempts reached. Stopping WebSocket manager.",
            )
            self.stop()

    def _reconnect_worker(self, delay: float) -> None:
        time.sleep(delay)

        if self.is_running:
            self.logger.info("Attempting WebSocket reconnection...")
            self._connect()

    def _connect(self) -> bool:
        try:
            if self.ws:
                self.ws.exit()

            self.ws = WebSocket(testnet=False, channel_type="spot")

            for symbol, topics in self.subscriptions.items():
                for topic in topics:
                    try:
                        if topic == "orderbook" and self.ws:
                            self.ws.orderbook_stream(
                                depth=25,
                                symbol=symbol,
                                callback=self._handle_message,
                            )
                            self.logger.info(
                                f"Restored order book subscription for {symbol}",
                            )
                        elif topic == "trade" and self.ws:
                            self.ws.trade_stream(
                                symbol=symbol,
                                callback=self._handle_message,
                            )
                            self.logger.info(
                                f"Restored trade subscription for {symbol}",
                            )
                        elif topic == "kline" and self.ws:
                            self.ws.kline_stream(
                                symbol=symbol,
                                interval="1",
                                callback=self._handle_message,
                            )
                            self.logger.info(
                                f"Restored kline subscription for {symbol}",
                            )
                    except Exception as e:
                        self.logger.error(
                            f"Error restoring {topic} subscription for {symbol}: {e}",
                        )

            self.reconnect_attempts = 0
            self.logger.info("WebSocket connection established successfully")
            return True

        except Exception as e:
            self.logger.error(f"Failed to establish WebSocket connection: {e}")
            self._handle_error(e)
            return False

    def subscribe_orderbook(self, symbol: str) -> None:
        if symbol not in self.subscriptions:
            self.subscriptions[symbol] = []

        if "orderbook" not in self.subscriptions[symbol]:
            self.subscriptions[symbol].append("orderbook")

        if self.ws and self.is_running:
            try:
                self.ws.orderbook_stream(
                    depth=50,
                    symbol=symbol,
                    callback=self._handle_message,
                )
                self.logger.debug(f"Subscribed to order book updates for {symbol}")
            except Exception as e:
                self.logger.error(f"Error subscribing to order book for {symbol}: {e}")

    def subscribe_trades(self, symbol: str) -> None:
        if symbol not in self.subscriptions:
            self.subscriptions[symbol] = []

        if "trade" not in self.subscriptions[symbol]:
            self.subscriptions[symbol].append("trade")

        if self.ws and self.is_running:
            try:
                self.ws.trade_stream(symbol=symbol, callback=self._handle_message)
                self.logger.debug(f"Subscribed to trade updates for {symbol}")
            except Exception as e:
                self.logger.error(f"Error subscribing to trades for {symbol}: {e}")

    def subscribe_kline(self, symbol: str, interval: str = "1") -> None:
        if symbol not in self.subscriptions:
            self.subscriptions[symbol] = []

        if "kline" not in self.subscriptions[symbol]:
            self.subscriptions[symbol].append("kline")

        if self.ws and self.is_running:
            try:
                self.ws.kline_stream(
                    symbol=symbol,
                    interval=interval,
                    callback=self._handle_message,
                )
                self.logger.info(f"Subscribed to kline updates for {symbol}")
            except Exception as e:
                self.logger.error(f"Error subscribing to kline for {symbol}: {e}")

    def start(self) -> None:
        if self.is_running:
            self.logger.warning("WebSocket manager is already running")
            return

        self.is_running = True
        self._connect()

    def stop(self) -> None:
        self.is_running = False

        if self.ws:
            try:
                self.ws.exit()
            except Exception as e:
                self.logger.error(f"Error closing WebSocket: {e}")
            finally:
                self.ws = None

        self.logger.info("WebSocket manager stopped")

    def is_connected(self) -> bool:
        return self.is_running and self.ws is not None

    def get_connection_status(self) -> dict[str, Any]:
        """Get connection status information.

        Returns:
            Dictionary with connection status details
        """
        return {
            "is_running": self.is_running,
            "is_connected": self.is_connected(),
            "reconnect_attempts": self.reconnect_attempts,
            "max_reconnect_attempts": self.max_reconnect_attempts,
            "subscriptions": dict(self.subscriptions),
            "callback_count": {k: len(v) for k, v in self.callbacks.items()},
        }
