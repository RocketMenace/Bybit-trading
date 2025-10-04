import csv
import os
import threading
import time
from typing import Any, Optional
import logging

from ..models.market_data import OrderBookUpdate, TradeData, PriceChange, CandleData
from ..config.settings import settings


class CSVDataWriter:
    def __init__(
        self,
        symbol: str,
        data_directory: str = "data",
        logger: logging.Logger | None = None,
    ):
        self.symbol = symbol
        self.data_directory = data_directory
        self.logger = logger or logging.getLogger(__name__)
        self.settings = settings

        os.makedirs(data_directory, exist_ok=True)

        self.orderbook_file = os.path.join(
            data_directory,
            f"orderbook_changes_{symbol}.csv",
        )
        self.trades_file = os.path.join(data_directory, f"trades_{symbol}.csv")
        self.price_changes_file = os.path.join(
            data_directory,
            f"price_changes_{symbol}.csv",
        )
        self.candles_file = os.path.join(data_directory, f"candles_{symbol}.csv")

        self.orderbook_buffer: list[dict[str, Any]] = []
        self.trades_buffer: list[dict[str, Any]] = []
        self.price_changes_buffer: list[dict[str, Any]] = []
        self.candles_buffer: list[dict[str, Any]] = []

        self._lock = threading.Lock()
        self._flush_thread: Optional[threading.Thread] = None
        self._stop_flush = False

        self._initialize_csv_files()

        self._start_flush_thread()

    def _initialize_csv_files(self) -> None:
        try:
            if not os.path.exists(self.orderbook_file):
                with open(self.orderbook_file, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(
                        [
                            "timestamp",
                            "symbol",
                            "update_id",
                            "price",
                            "side",
                            "volume",
                            "prev_price",
                            "price_change",
                        ],
                    )

            if not os.path.exists(self.trades_file):
                with open(self.trades_file, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(
                        [
                            "timestamp",
                            "symbol",
                            "price",
                            "quantity",
                            "side",
                            "trade_id",
                        ],
                    )

            if not os.path.exists(self.price_changes_file):
                with open(
                    self.price_changes_file,
                    "w",
                    newline="",
                    encoding="utf-8",
                ) as f:
                    writer = csv.writer(f)
                    writer.writerow(
                        [
                            "timestamp",
                            "symbol",
                            "price",
                            "price_change_5min",
                            "avg_price_change_5min",
                        ],
                    )

            if not os.path.exists(self.candles_file):
                with open(self.candles_file, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(
                        [
                            "timestamp",
                            "symbol",
                            "open",
                            "high",
                            "low",
                            "close",
                            "volume",
                            "interval",
                        ],
                    )

            self.logger.info(f"Initialized CSV files for {self.symbol}")

        except Exception as e:
            self.logger.error(f"Error initializing CSV files for {self.symbol}: {e}")

    def _start_flush_thread(self) -> None:
        self._stop_flush = False
        self._flush_thread = threading.Thread(target=self._flush_worker, daemon=True)
        if self._flush_thread:
            self._flush_thread.start()

    def _flush_worker(self) -> None:
        while not self._stop_flush:
            time.sleep(self.settings.csv_flush_interval)
            self.flush_all_buffers()

    def write_orderbook_changes(self, data: OrderBookUpdate) -> None:
        with self._lock:
            row = {
                "timestamp": data.timestamp.isoformat(),
                "symbol": data.symbol,
                "update_id": data.update_id,
                "price": data.price,
                "side": data.side.value,
                "volume": data.volume,
                "prev_price": data.prev_price,
                "price_change": data.price_change,
            }
            self.orderbook_buffer.append(row)

            if len(self.orderbook_buffer) >= self.settings.csv_buffer_size:
                self._flush_orderbook_buffer()

    def write_trades(self, data: TradeData) -> None:
        with self._lock:
            row = {
                "timestamp": data.timestamp.isoformat(),
                "symbol": data.symbol,
                "price": data.price,
                "quantity": data.quantity,
                "side": data.side.value,
                "trade_id": data.trade_id,
            }
            self.trades_buffer.append(row)

            if len(self.trades_buffer) >= self.settings.csv_buffer_size:
                self._flush_trades_buffer()

    def write_price_changes(self, data: PriceChange) -> None:
        with self._lock:
            row = {
                "timestamp": data.timestamp.isoformat(),
                "symbol": data.symbol,
                "price": data.price,
                "price_change_5min": data.price_change_5min,
                "avg_price_change_5min": data.avg_price_change_5min,
            }
            self.price_changes_buffer.append(row)

            if len(self.price_changes_buffer) >= self.settings.csv_buffer_size:
                self._flush_price_changes_buffer()

    def write_candles(self, data: CandleData) -> None:
        with self._lock:
            row = {
                "timestamp": data.timestamp.isoformat(),
                "symbol": data.symbol,
                "open": data.open,
                "high": data.high,
                "low": data.low,
                "close": data.close,
                "volume": data.volume,
                "interval": data.interval,
            }
            self.candles_buffer.append(row)

            if len(self.candles_buffer) >= self.settings.csv_buffer_size:
                self._flush_candles_buffer()

    def _flush_orderbook_buffer(self) -> None:
        if not self.orderbook_buffer:
            return

        try:
            with open(self.orderbook_file, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                for row in self.orderbook_buffer:
                    writer.writerow(
                        [
                            row["timestamp"],
                            row["symbol"],
                            row["update_id"],
                            row["price"],
                            row["side"],
                            row["volume"],
                            row["prev_price"],
                            row["price_change"],
                        ],
                    )

            self.logger.debug(
                f"Flushed {len(self.orderbook_buffer)} order book records for {self.symbol}",
            )
            self.orderbook_buffer.clear()

        except Exception as e:
            self.logger.error(
                f"Error flushing order book buffer for {self.symbol}: {e}",
            )

    def _flush_trades_buffer(self) -> None:
        if not self.trades_buffer:
            return

        try:
            with open(self.trades_file, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                for row in self.trades_buffer:
                    writer.writerow(
                        [
                            row["timestamp"],
                            row["symbol"],
                            row["price"],
                            row["quantity"],
                            row["side"],
                            row["trade_id"],
                        ],
                    )

            self.logger.debug(
                f"Flushed {len(self.trades_buffer)} trade records for {self.symbol}",
            )
            self.trades_buffer.clear()

        except Exception as e:
            self.logger.error(f"Error flushing trades buffer for {self.symbol}: {e}")

    def _flush_price_changes_buffer(self) -> None:
        if not self.price_changes_buffer:
            return

        try:
            with open(self.price_changes_file, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                for row in self.price_changes_buffer:
                    writer.writerow(
                        [
                            row["timestamp"],
                            row["symbol"],
                            row["price"],
                            row["price_change_5min"],
                            row["avg_price_change_5min"],
                        ],
                    )

            self.logger.debug(
                f"Flushed {len(self.price_changes_buffer)} price change records for {self.symbol}",
            )
            self.price_changes_buffer.clear()

        except Exception as e:
            self.logger.error(
                f"Error flushing price changes buffer for {self.symbol}: {e}",
            )

    def _flush_candles_buffer(self) -> None:
        if not self.candles_buffer:
            return

        try:
            with open(self.candles_file, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                for row in self.candles_buffer:
                    writer.writerow(
                        [
                            row["timestamp"],
                            row["symbol"],
                            row["open"],
                            row["high"],
                            row["low"],
                            row["close"],
                            row["volume"],
                            row["interval"],
                        ],
                    )

            self.logger.debug(
                f"Flushed {len(self.candles_buffer)} candle records for {self.symbol}",
            )
            self.candles_buffer.clear()

        except Exception as e:
            self.logger.error(f"Error flushing candles buffer for {self.symbol}: {e}")

    def flush_all_buffers(self) -> None:
        with self._lock:
            self._flush_orderbook_buffer()
            self._flush_trades_buffer()
            self._flush_price_changes_buffer()
            self._flush_candles_buffer()

    def get_buffer_stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "orderbook_buffer": len(self.orderbook_buffer),
                "trades_buffer": len(self.trades_buffer),
                "price_changes_buffer": len(self.price_changes_buffer),
                "candles_buffer": len(self.candles_buffer),
            }

    def close(self) -> None:
        self._stop_flush = True

        if self._flush_thread and self._flush_thread.is_alive():
            self._flush_thread.join(timeout=5.0)

        self.flush_all_buffers()

        self.logger.info(f"Closed CSV data writer for {self.symbol}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
