from abc import ABC, abstractmethod
import logging

from ..models.market_data import CandleData, TradeData, OrderBookSnapshot


class DataCollector(ABC):
    def __init__(self, symbol: str, logger: logging.Logger | None = None):
        self.symbol = symbol
        self.logger = logger or logging.getLogger(__name__)
        self.is_running = False

    @abstractmethod
    def fetch_historical_data(
        self,
        interval: str = "1",
        limit: int = 240,
    ) -> list[CandleData]:
        pass

    @abstractmethod
    def fetch_recent_trades(self, limit: int = 500) -> list[TradeData]:
        pass

    @abstractmethod
    def get_orderbook_snapshot(self, depth: int = 50) -> OrderBookSnapshot:
        pass

    @abstractmethod
    def start_realtime_stream(self) -> None:
        pass

    @abstractmethod
    def stop_realtime_stream(self) -> None:
        pass

    def is_connected(self) -> bool:
        return self.is_running
