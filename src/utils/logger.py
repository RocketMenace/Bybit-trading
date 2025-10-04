import logging
import sys
from datetime import datetime
from typing import Any, Dict

from ..config.settings import settings


def setup_logging(
    log_level: str | None = None,
    format_string: str | None = None,
) -> logging.Logger:
    level = log_level or settings.log_level
    log_level_num = getattr(logging, level.upper(), logging.INFO)

    if format_string is None:
        format_string = "[%(asctime)s] %(levelname)s: %(message)s"

    formatter = logging.Formatter(format_string, datefmt="%Y-%m-%d %H:%M:%S")

    logger = logging.getLogger()
    logger.setLevel(log_level_num)

    logger.handlers.clear()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level_num)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    logger.propagate = False

    return logger


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


class TradingLogger:
    def __init__(self, name: str, logger: logging.Logger | None = None):
        self.name = name
        self.logger = logger or get_logger(name)
        self.stats: Dict[str, Any] = {
            "orders_processed": 0,
            "errors_encountered": 0,
            "warnings_issued": 0,
            "start_time": datetime.now(),
        }

    def log_orderbook_change(
        self,
        symbol: str,
        update_id: int,
        price: float,
        volume: float,
    ) -> None:
        self.logger.info(
            f"Order book update for {symbol}: ID={update_id}, Price={price}, Volume={volume}",
        )
        self.stats["orders_processed"] += 1

    def log_trade_execution(
        self,
        symbol: str,
        trade_id: str,
        price: float,
        quantity: float,
        side: str,
    ) -> None:
        self.logger.info(
            f"Trade executed for {symbol}: ID={trade_id}, Price={price}, "
            f"Quantity={quantity}, Side={side}",
        )
        self.stats["orders_processed"] += 1

    def log_large_order(
        self,
        symbol: str,
        price: float,
        volume: float,
        threshold: float,
    ) -> None:
        self.logger.warning(
            f"Large order detected for {symbol}: Price={price}, "
            f"Volume={volume} (threshold: {threshold})",
        )
        self.stats["warnings_issued"] += 1

    def log_price_anomaly(
        self,
        symbol: str,
        price: float,
        expected_price: float,
        deviation: float,
    ) -> None:
        self.logger.warning(
            f"Price anomaly detected for {symbol}: Actual={price}, "
            f"Expected={expected_price}, Deviation={deviation:.2f}%",
        )
        self.stats["warnings_issued"] += 1

    def log_connection_status(
        self,
        service: str,
        status: str,
        details: str = "",
    ) -> None:
        message = f"{service} connection: {status}"
        if details:
            message += f" - {details}"

        if status.lower() in ["connected", "established"]:
            self.logger.info(message)
        elif status.lower() in ["disconnected", "failed", "error"]:
            self.logger.error(message)
            self.stats["errors_encountered"] += 1
        else:
            self.logger.warning(message)

    def log_rate_limit(self, service: str, retry_after: int) -> None:
        self.logger.warning(
            f"Rate limit reached for {service}. Retrying after {retry_after} seconds",
        )
        self.stats["warnings_issued"] += 1

    def log_data_collection_stats(
        self,
        symbol: str,
        data_type: str,
        count: int,
        duration: float,
    ) -> None:
        self.logger.info(
            f"Collected {count} {data_type} records for {symbol} in {duration:.2f}s",
        )

    def log_error(self, error: Exception, context: str = "") -> None:
        message = f"Error{context}: {error}"
        self.logger.error(message)
        self.stats["errors_encountered"] += 1

    def get_stats(self) -> Dict[str, Any]:
        start_time = self.stats["start_time"]
        if isinstance(start_time, datetime):
            runtime = datetime.now() - start_time
        else:
            runtime = datetime.now() - datetime.now()  # fallback
        return {
            **self.stats,
            "runtime_seconds": runtime.total_seconds(),
            "runtime_formatted": str(runtime).split(".")[0],  # Remove microseconds
        }

    def reset_stats(self) -> None:
        self.stats = {
            "orders_processed": 0,
            "errors_encountered": 0,
            "warnings_issued": 0,
            "start_time": datetime.now(),
        }
