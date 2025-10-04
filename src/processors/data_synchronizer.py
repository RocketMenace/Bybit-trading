import time
import logging
from datetime import datetime, timezone, timedelta
from collections import defaultdict, deque
import threading
from typing import Any

from ..models.market_data import CandleData, OrderBookUpdate, TradeData
from ..config.settings import settings


class DataSynchronizer:
    def __init__(self, symbol: str, logger: logging.Logger | None = None):
        self.symbol = symbol
        self.logger = logger or logging.getLogger(__name__)
        self.settings = settings

        self.candle_data: deque = deque(maxlen=1000)
        self.orderbook_data: deque = deque(maxlen=1000)
        self.trade_data: deque = deque(maxlen=1000)

        self.last_sync_time: datetime | None = None
        self.sync_interval = 5
        self._lock = threading.Lock()

        self.price_history: list[tuple[datetime, float]] = []
        self.max_price_history = 1000

        self.stats = {
            "candles_processed": 0,
            "orderbook_updates_processed": 0,
            "trades_processed": 0,
            "sync_operations": 0,
            "last_sync_duration": 0.0,
        }

    def add_candle_data(self, candle: CandleData) -> None:
        with self._lock:
            self.candle_data.append(candle)
            self.stats["candles_processed"] += 1

    def add_orderbook_data(self, update: OrderBookUpdate) -> None:
        with self._lock:
            self.orderbook_data.append(update)
            self.stats["orderbook_updates_processed"] += 1

    def add_trade_data(self, trade: TradeData) -> None:
        with self._lock:
            self.trade_data.append(trade)
            self.stats["trades_processed"] += 1

    def synchronize_timestamps(
        self,
        candle_data: list[CandleData],
        orderbook_data: list[OrderBookUpdate],
        trade_data: list[TradeData],
    ) -> dict[str, list[Any]]:
        start_time = time.time()

        candle_index = self._create_time_index(candle_data)
        orderbook_index = self._create_time_index(orderbook_data)
        trade_index = self._create_time_index(trade_data)

        all_times = (
            set(candle_index.keys())
            | set(orderbook_index.keys())
            | set(trade_index.keys())
        )
        if not all_times:
            return {"candles": [], "orderbook": [], "trades": []}

        min_time = min(all_times)
        max_time = max(all_times)

        synchronized: dict[str, list] = {"candles": [], "orderbook": [], "trades": []}

        current_time = min_time
        while current_time <= max_time:
            time_window = current_time + timedelta(seconds=1)

            candles_in_window = self._get_data_in_window(
                candle_index,
                current_time,
                time_window,
            )
            orderbook_in_window = self._get_data_in_window(
                orderbook_index,
                current_time,
                time_window,
            )
            trades_in_window = self._get_data_in_window(
                trade_index,
                current_time,
                time_window,
            )

            synchronized["candles"].extend(candles_in_window)
            synchronized["orderbook"].extend(orderbook_in_window)
            synchronized["trades"].extend(trades_in_window)

            current_time = time_window

        sync_duration = time.time() - start_time
        self.stats["sync_operations"] += 1
        self.stats["last_sync_duration"] = sync_duration

        self.logger.debug(
            f"Synchronized {len(synchronized['candles'])} candles, "
            f"{len(synchronized['orderbook'])} orderbook updates, "
            f"{len(synchronized['trades'])} trades in {sync_duration:.3f}s",
        )

        return synchronized

    def _create_time_index(self, data_list: list[Any]) -> dict[datetime, list[Any]]:
        index = defaultdict(list)
        for item in data_list:
            if hasattr(item, "timestamp"):
                rounded_time = item.timestamp.replace(microsecond=0)
                index[rounded_time].append(item)
        return dict(index)

    def _get_data_in_window(
        self,
        time_index: dict[datetime, list[Any]],
        start_time: datetime,
        end_time: datetime,
    ) -> list[Any]:
        result = []
        for timestamp, data_list in time_index.items():
            if start_time <= timestamp < end_time:
                result.extend(data_list)
        return result

    def calculate_5min_averages(self) -> dict[str, float]:
        current_time = datetime.now(timezone.utc)
        cutoff_time = current_time - timedelta(minutes=5)

        with self._lock:
            # Calculate averages from recent data
            recent_candles = [c for c in self.candle_data if c.timestamp >= cutoff_time]
            recent_trades = [t for t in self.trade_data if t.timestamp >= cutoff_time]
            recent_orderbook = [
                o for o in self.orderbook_data if o.timestamp >= cutoff_time
            ]

        averages = {
            "avg_volume_5min": 0.0,
            "avg_trade_size_5min": 0.0,
            "avg_price_5min": 0.0,
            "total_trades_5min": len(recent_trades),
            "total_volume_5min": 0.0,
            "orderbook_updates_5min": len(recent_orderbook),
        }

        if recent_candles:
            total_volume = sum(c.volume for c in recent_candles)
            avg_price = sum(c.close for c in recent_candles) / len(recent_candles)
            averages["avg_volume_5min"] = total_volume / len(recent_candles)
            averages["avg_price_5min"] = avg_price
            averages["total_volume_5min"] = total_volume

        if recent_trades:
            avg_trade_size = sum(t.quantity for t in recent_trades) / len(recent_trades)
            averages["avg_trade_size_5min"] = avg_trade_size

        return averages

    def detect_price_anomalies(self, threshold: float = 3.0) -> list[dict[str, Any]]:
        if len(self.price_history) < 10:
            return []

        prices = [price for _, price in self.price_history[-100:]]  # Last 100 prices
        if len(prices) < 10:
            return []

        mean_price = sum(prices) / len(prices)
        variance = sum((p - mean_price) ** 2 for p in prices) / len(prices)
        std_dev = variance**0.5

        anomalies = []
        for timestamp, price in self.price_history[-50:]:  # Check last 50 prices
            if std_dev > 0:
                z_score = abs(price - mean_price) / std_dev
                if z_score > threshold:
                    anomalies.append(
                        {
                            "timestamp": timestamp,
                            "price": price,
                            "z_score": z_score,
                            "mean_price": mean_price,
                            "std_dev": std_dev,
                        },
                    )

        return anomalies

    def get_correlation_analysis(self) -> dict[str, float]:
        if len(self.price_history) < 10:
            return {}

        prices = [price for _, price in self.price_history[-100:]]

        with self._lock:
            recent_trades = list(self.trade_data)[-100:]
            recent_candles = list(self.candle_data)[-100:]

        correlations = {}

        if len(recent_trades) >= 10:
            trade_volumes = [t.quantity for t in recent_trades]
            if len(trade_volumes) == len(prices):
                correlations["price_volume_correlation"] = self._calculate_correlation(
                    prices[: len(trade_volumes)],
                    trade_volumes,
                )

        if len(recent_candles) >= 10:
            candle_volumes = [c.volume for c in recent_candles]
            if len(candle_volumes) == len(prices):
                correlations["price_candle_volume_correlation"] = (
                    self._calculate_correlation(
                        prices[: len(candle_volumes)],
                        candle_volumes,
                    )
                )

        return correlations

    def _calculate_correlation(self, x: list[float], y: list[float]) -> float:
        if len(x) != len(y) or len(x) < 2:
            return 0.0

        n = len(x)
        sum_x = sum(x)
        sum_y = sum(y)
        sum_xy = sum(x[i] * y[i] for i in range(n))
        sum_x2 = sum(xi**2 for xi in x)
        sum_y2 = sum(yi**2 for yi in y)

        numerator = n * sum_xy - sum_x * sum_y
        denominator = ((n * sum_x2 - sum_x**2) * (n * sum_y2 - sum_y**2)) ** 0.5

        if denominator == 0:
            return 0.0

        return numerator / denominator

    def update_price_history(self, timestamp: datetime, price: float) -> None:
        with self._lock:
            self.price_history.append((timestamp, price))

            if len(self.price_history) > self.max_price_history:
                self.price_history = self.price_history[-self.max_price_history :]

    def get_synchronization_stats(self) -> dict[str, Any]:
        with self._lock:
            buffer_sizes = {
                "candle_buffer": len(self.candle_data),
                "orderbook_buffer": len(self.orderbook_data),
                "trade_buffer": len(self.trade_data),
                "price_history_size": len(self.price_history),
            }

        return {
            "symbol": self.symbol,
            "last_sync_time": self.last_sync_time,
            "buffer_sizes": buffer_sizes,
            "statistics": self.stats.copy(),
            "sync_interval": self.sync_interval,
        }

    def clear_old_data(self, max_age_minutes: int = 60) -> None:
        cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)

        with self._lock:
            self.candle_data = deque(
                [c for c in self.candle_data if c.timestamp >= cutoff_time],
                maxlen=self.candle_data.maxlen,
            )

            self.orderbook_data = deque(
                [o for o in self.orderbook_data if o.timestamp >= cutoff_time],
                maxlen=self.orderbook_data.maxlen,
            )

            self.trade_data = deque(
                [t for t in self.trade_data if t.timestamp >= cutoff_time],
                maxlen=self.trade_data.maxlen,
            )

            self.price_history = [
                (ts, price) for ts, price in self.price_history if ts >= cutoff_time
            ]

        self.logger.info(
            f"Cleared data older than {max_age_minutes} minutes for {self.symbol}",
        )
