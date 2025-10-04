import logging
from datetime import datetime, timezone
from typing import Any

from ..models.market_data import OrderBookUpdate, OrderBookSnapshot, LargeOrder, Side
from ..config.settings import settings


class OrderBookManager:
    def __init__(self, symbol: str, logger: logging.Logger | None = None):
        self.symbol = symbol
        self.logger = logger or logging.getLogger(__name__)
        self.settings = settings

        self.bids: dict[float, float] = {}
        self.asks: dict[float, float] = {}
        self.update_id: int = 0
        self.last_price: float = 0.0
        self.last_update_time: datetime | None = None

        self.price_history: list[tuple[datetime, float]] = []
        self.max_history_size = 1000

        self.large_orders: list[LargeOrder] = []
        self.max_large_orders = 100

    def initialize_from_snapshot(self, snapshot: OrderBookSnapshot) -> None:
        self.bids = snapshot.bids.copy()
        self.asks = snapshot.asks.copy()
        self.update_id = snapshot.update_id
        self.last_update_time = snapshot.timestamp

        if self.bids and self.asks:
            best_bid = max(self.bids.keys())
            best_ask = min(self.asks.keys())
            self.last_price = (best_bid + best_ask) / 2

        self.logger.debug(
            f"Initialized order book for {self.symbol} with {len(self.bids)} bids and {len(self.asks)} asks",
        )

    def apply_update(self, update: OrderBookUpdate) -> None:
        try:
            if update.update_id <= self.update_id:
                self.logger.warning(
                    f"Out-of-sequence update: {update.update_id} <= {self.update_id}",
                )
                return

            if update.side == Side.BID:
                if update.volume == 0:
                    self.bids.pop(update.price, None)
                else:
                    self.bids[update.price] = update.volume
            else:
                if update.volume == 0:
                    self.asks.pop(update.price, None)
                else:
                    self.asks[update.price] = update.volume

            self.update_id = update.update_id
            self.last_update_time = update.timestamp

            if self.bids and self.asks:
                best_bid = max(self.bids.keys())
                best_ask = min(self.asks.keys())
                new_price = (best_bid + best_ask) / 2

                self._update_price_history(update.timestamp, new_price)

                self._check_large_order(update, new_price)

                self.last_price = new_price

        except Exception as e:
            self.logger.error(f"Error applying order book update: {e}")

    def _update_price_history(self, timestamp: datetime, price: float) -> None:
        self.price_history.append((timestamp, price))

        if len(self.price_history) > self.max_history_size:
            self.price_history = self.price_history[-self.max_history_size :]

    def _check_large_order(self, update: OrderBookUpdate, current_price: float) -> None:
        if update.volume >= self.settings.large_order_threshold:
            large_order = LargeOrder(
                symbol=self.symbol,
                timestamp=update.timestamp,
                price=update.price,
                volume=update.volume,
                side=update.side,
                threshold=self.settings.large_order_threshold,
            )

            self.large_orders.append(large_order)

            if len(self.large_orders) > self.max_large_orders:
                self.large_orders = self.large_orders[-self.max_large_orders :]

            large_orders_count = len(
                [o for o in self.large_orders if o.timestamp >= update.timestamp],
            )
            self.logger.info(
                f"{large_orders_count} large orderbook changes detected for {self.symbol}",
            )

            self._check_price_deviation(update, current_price)

    def _check_price_deviation(
        self,
        update: OrderBookUpdate,
        current_price: float,
    ) -> None:
        if len(self.price_history) < 10:
            return

        recent_prices = [price for _, price in self.price_history[-10:]]
        avg_price = sum(recent_prices) / len(recent_prices)

        if avg_price > 0:
            deviation = abs(current_price - avg_price) / avg_price

            if deviation > 0.03:
                self.logger.warning(
                    f"Price deviation exceeded 3x average for {self.symbol}",
                )

    def calculate_price_change(self, period_minutes: int = 5) -> float:
        if not self.price_history:
            return 0.0

        current_time = datetime.now(timezone.utc)
        cutoff_time = current_time.replace(minute=current_time.minute - period_minutes)

        historical_price = None
        for timestamp, price in reversed(self.price_history):
            if timestamp <= cutoff_time:
                historical_price = price
                break

        if historical_price is None or self.last_price == 0:
            return 0.0

        return ((self.last_price - historical_price) / historical_price) * 100

    def calculate_5min_average_change(self) -> float:
        if len(self.price_history) < 2:
            return 0.0

        changes = []

        for i in range(5, len(self.price_history), 5):
            if i >= len(self.price_history):
                break

            current_price = self.price_history[i][1]
            historical_price = self.price_history[i - 5][1]

            if historical_price > 0:
                change = ((current_price - historical_price) / historical_price) * 100
                changes.append(change)

        return sum(changes) / len(changes) if changes else 0.0

    def detect_large_orders(self, threshold: float | None = None) -> list[LargeOrder]:
        if threshold is None:
            threshold = self.settings.large_order_threshold

        return [order for order in self.large_orders if order.volume >= threshold]

    def get_best_bid_ask(self) -> tuple[float | None, float | None]:
        best_bid = max(self.bids.keys()) if self.bids else None
        best_ask = min(self.asks.keys()) if self.asks else None
        return best_bid, best_ask

    def get_spread(self) -> float | None:
        best_bid, best_ask = self.get_best_bid_ask()
        if best_bid and best_ask:
            return best_ask - best_bid
        return None

    def get_spread_percentage(self) -> float | None:
        spread = self.get_spread()
        if spread and self.last_price > 0:
            return (spread / self.last_price) * 100
        return None

    def get_market_depth(
        self,
        levels: int = 10,
    ) -> dict[str, list[tuple[float, float]]]:
        sorted_bids = sorted(self.bids.items(), key=lambda x: x[0], reverse=True)
        sorted_asks = sorted(self.asks.items(), key=lambda x: x[0])

        return {"bids": sorted_bids[:levels], "asks": sorted_asks[:levels]}

    def get_order_book_stats(self) -> dict[str, Any]:
        best_bid, best_ask = self.get_best_bid_ask()
        spread = self.get_spread()
        spread_pct = self.get_spread_percentage()

        return {
            "symbol": self.symbol,
            "timestamp": self.last_update_time,
            "update_id": self.update_id,
            "last_price": self.last_price,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "spread": spread,
            "spread_percentage": spread_pct,
            "bid_levels": len(self.bids),
            "ask_levels": len(self.asks),
            "total_bid_volume": sum(self.bids.values()),
            "total_ask_volume": sum(self.asks.values()),
            "price_change_5min": self.calculate_price_change(5),
            "avg_price_change_5min": self.calculate_5min_average_change(),
            "large_orders_count": len(self.large_orders),
            "price_history_size": len(self.price_history),
        }
