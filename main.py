import signal
import sys
import time
from datetime import datetime, timezone
from src.config.settings import settings

from src.collectors import (
    BybitHistoricalCollector,
    BybitRealtimeCollector,
    WebSocketManager,
)
from src.processors import OrderBookManager, CSVDataWriter, DataSynchronizer
from src.models import OrderBookUpdate, TradeData, PriceChange
from src.utils import setup_logging, ErrorHandler
from src.utils.logger import TradingLogger


class BybitTradingApp:
    def __init__(self):
        self.settings = settings
        self.logger = setup_logging(
            log_level=self.settings.log_level,
        )
        self.trading_logger = TradingLogger("BybitTradingApp", self.logger)
        self.error_handler = ErrorHandler(self.logger)

        self.historical_collectors: dict[str, BybitHistoricalCollector] = dict()
        self.realtime_collectors: dict[str, BybitRealtimeCollector] = dict()

        self.orderbook_managers: dict[str, OrderBookManager] = dict()
        self.csv_writers: dict[str, CSVDataWriter] = dict()
        self.data_synchronizers: dict[str, DataSynchronizer] = dict()

        self.ws_manager = WebSocketManager(self.logger)

        self.is_running = False
        self.start_time = None

    def initialize_symbols(self) -> None:
        self.logger.info(
            f"Initializing data collection for symbols: {self.settings.symbols}",
        )

        for symbol in self.settings.symbols:
            self.historical_collectors[symbol] = BybitHistoricalCollector(
                symbol,
                self.logger,
            )
            self.realtime_collectors[symbol] = BybitRealtimeCollector(
                symbol,
                self.logger,
            )

            self.orderbook_managers[symbol] = OrderBookManager(symbol, self.logger)
            self.csv_writers[symbol] = CSVDataWriter(
                symbol,
                self.settings.data_directory,
                self.logger,
            )
            self.data_synchronizers[symbol] = DataSynchronizer(symbol, self.logger)

            self._setup_callbacks(symbol)

        self.logger.info(f"Initialized {len(self.settings.symbols)} symbols")

    def _setup_callbacks(self, symbol: str) -> None:
        def orderbook_callback(update_data):
            try:
                if isinstance(update_data, str):
                    import json

                    try:
                        update_data = json.loads(update_data)
                    except json.JSONDecodeError:
                        self.logger.warning(
                            f"Received non-JSON string in orderbook callback: {update_data}",
                        )
                        return
                elif not isinstance(update_data, (list, dict)):
                    self.logger.warning(
                        f"Unexpected orderbook data type: {type(update_data)}",
                    )
                    return

                if isinstance(update_data, dict):
                    update_data = [update_data]

                for item in update_data:
                    if not isinstance(item, dict):
                        self.logger.warning(
                            f"Orderbook item is not a dict: {type(item)}",
                        )
                        continue

                    if "b" in item and "a" in item and "s" in item:
                        symbol_name = item.get("s", symbol)
                        update_id = item.get("u", 0)

                        try:
                            bids_dict = {}
                            asks_dict = {}

                            bids = item.get("b", [])
                            for bid in bids:
                                if len(bid) >= 2:
                                    try:
                                        price = float(bid[0])
                                        volume = float(bid[1])
                                        bids_dict[price] = volume
                                    except (ValueError, TypeError) as e:
                                        self.logger.warning(
                                            f"Error parsing bid order: {e}, data: {bid}",
                                        )
                                        continue

                            asks = item.get("a", [])
                            for ask in asks:
                                if len(ask) >= 2:
                                    try:
                                        price = float(ask[0])
                                        volume = float(ask[1])
                                        asks_dict[price] = volume
                                    except (ValueError, TypeError) as e:
                                        self.logger.warning(
                                            f"Error parsing ask order: {e}, data: {ask}",
                                        )
                                        continue

                            from src.models.market_data import OrderBookSnapshot

                            snapshot = OrderBookSnapshot(
                                timestamp=datetime.now(timezone.utc),
                                symbol=symbol_name,
                                update_id=update_id,
                                bids=bids_dict,
                                asks=asks_dict,
                            )

                            prev_update_id = getattr(
                                self.orderbook_managers[symbol],
                                "_last_update_id",
                                None,
                            )
                            current_time = datetime.now(timezone.utc)
                            last_process_time = getattr(
                                self.orderbook_managers[symbol],
                                "_last_process_time",
                                None,
                            )

                            if (prev_update_id and prev_update_id == update_id) or (
                                last_process_time
                                and (current_time - last_process_time).total_seconds()
                                < 0.1
                            ):
                                continue

                            self.orderbook_managers[symbol]._last_update_id = update_id
                            self.orderbook_managers[
                                symbol
                            ]._last_process_time = current_time

                            self.orderbook_managers[symbol].initialize_from_snapshot(
                                snapshot,
                            )

                            large_orders_count = 0
                            for price, volume in bids_dict.items():
                                if volume >= self.settings.large_order_threshold:
                                    large_orders_count += 1
                            for price, volume in asks_dict.items():
                                if volume >= self.settings.large_order_threshold:
                                    large_orders_count += 1

                            if large_orders_count > 0:
                                self.logger.info(
                                    f"{large_orders_count} large orderbook changes detected for {symbol_name}",
                                )

                            if bids_dict and asks_dict:
                                best_bid = max(bids_dict.keys())
                                best_ask = min(asks_dict.keys())
                                current_price = (best_bid + best_ask) / 2

                                self.logger.debug(
                                    f"Price calculation for {symbol_name}: best_bid={best_bid}, best_ask={best_ask}, current_price={current_price}",
                                )

                                prev_price = getattr(
                                    self.orderbook_managers[symbol],
                                    "last_price",
                                    None,
                                )
                                self.logger.debug(
                                    f"Previous price for {symbol_name}: {prev_price}",
                                )
                                price_change = None

                                if prev_price and prev_price > 0:
                                    price_change = current_price - prev_price

                                    price_change_pct = abs(price_change) / prev_price
                                    if price_change_pct > 0.03:
                                        self.logger.warning(
                                            f"Price deviation exceeded 3x average for {symbol_name}",
                                        )

                                    self.logger.debug(
                                        f"Price change for {symbol_name}: {prev_price} -> {current_price} = {price_change}",
                                    )
                                else:
                                    if prev_price is None:
                                        self.logger.debug(
                                            f"First snapshot for {symbol_name}, no previous price",
                                        )
                                        price_change = None
                                    else:
                                        self.logger.debug(
                                            f"No previous price for {symbol_name}",
                                        )
                                        price_change = None

                                self.orderbook_managers[
                                    symbol
                                ].last_price = current_price

                                for price, volume in bids_dict.items():
                                    try:
                                        update = OrderBookUpdate(
                                            timestamp=datetime.now(timezone.utc),
                                            symbol=symbol_name,
                                            update_id=update_id,
                                            price=price,
                                            side="Buy",
                                            volume=volume,
                                            prev_price=prev_price,
                                            price_change=price_change,
                                        )
                                        self.csv_writers[
                                            symbol
                                        ].write_orderbook_changes(update)
                                        self.data_synchronizers[
                                            symbol
                                        ].add_orderbook_data(update)
                                    except Exception as e:
                                        self.logger.debug(
                                            f"Error creating bid update: {e}",
                                        )
                                        continue

                                for price, volume in asks_dict.items():
                                    try:
                                        update = OrderBookUpdate(
                                            timestamp=datetime.now(timezone.utc),
                                            symbol=symbol_name,
                                            update_id=update_id,
                                            price=price,
                                            side="Sell",
                                            volume=volume,
                                            prev_price=prev_price,
                                            price_change=price_change,
                                        )
                                        self.csv_writers[
                                            symbol
                                        ].write_orderbook_changes(update)
                                        self.data_synchronizers[
                                            symbol
                                        ].add_orderbook_data(update)
                                    except Exception as e:
                                        self.logger.debug(
                                            f"Error creating ask update: {e}",
                                        )
                                        continue

                        except Exception as e:
                            self.logger.error(
                                f"Error processing order book snapshot: {e}",
                            )
                            continue
                    else:
                        self.logger.debug(
                            f"Unexpected orderbook format: {list(item.keys())}",
                        )
                        continue

            except Exception as e:
                self.error_handler.log_error_with_context(
                    e,
                    {"symbol": symbol, "data_type": "orderbook"},
                )

        def trade_callback(trade_data):
            try:
                if isinstance(trade_data, str):
                    import json

                    try:
                        trade_data = json.loads(trade_data)
                    except json.JSONDecodeError:
                        self.logger.warning(
                            f"Received non-JSON string in trade callback: {trade_data}",
                        )
                        return
                elif not isinstance(trade_data, (list, dict)):
                    self.logger.warning(
                        f"Unexpected trade data type: {type(trade_data)}",
                    )
                    return

                if isinstance(trade_data, dict):
                    trade_data = [trade_data]

                for item in trade_data:
                    if not isinstance(item, dict):
                        self.logger.warning(f"Trade item is not a dict: {type(item)}")
                        continue

                    try:
                        timestamp_value = (
                            item.get("T") or item.get("timestamp") or item.get("ts")
                        )
                        if not timestamp_value:
                            self.logger.warning(
                                f"No timestamp field found in trade item: {item}",
                            )
                            continue

                        if isinstance(timestamp_value, (int, float)):
                            timestamp = datetime.fromtimestamp(
                                timestamp_value / 1000,
                                tz=timezone.utc,
                            )
                        else:
                            timestamp_str = str(timestamp_value)
                            if timestamp_str.endswith("Z"):
                                timestamp_str = timestamp_str[:-1] + "+00:00"
                            timestamp = datetime.fromisoformat(timestamp_str)

                        trade_id = (
                            item.get("i") or item.get("tradeId") or item.get("id")
                        )
                        price = item.get("p") or item.get("price")
                        quantity = (
                            item.get("v") or item.get("volume") or item.get("size")
                        )
                        side = item.get("S") or item.get("side")

                        if not all([trade_id, price, quantity, side]):
                            self.logger.warning(
                                f"Missing required fields in trade item: {item}",
                            )
                            continue

                        trade = TradeData(
                            timestamp=timestamp,
                            symbol=symbol,
                            trade_id=trade_id,
                            price=float(price),
                            quantity=float(quantity),
                            side=side,
                        )
                    except (ValueError, TypeError) as e:
                        self.logger.debug(
                            f"Error parsing trade item: {e}, data: {item}",
                        )
                        continue

                    self.csv_writers[symbol].write_trades(trade)

                    self.data_synchronizers[symbol].add_trade_data(trade)

            except Exception as e:
                self.error_handler.log_error_with_context(
                    e,
                    {"symbol": symbol, "data_type": "trade"},
                )

        self.ws_manager.add_callback("orderbook", orderbook_callback)
        self.ws_manager.add_callback("trade", trade_callback)

    def fetch_initial_data(self) -> None:
        self.logger.info("Fetching initial historical data...")

        for symbol in self.settings.symbols:
            try:
                candles = self.historical_collectors[symbol].fetch_historical_data(
                    interval=self.settings.candle_interval,
                    limit=self.settings.historical_candles_limit,
                )

                for candle in candles:
                    self.csv_writers[symbol].write_candles(candle)
                    self.data_synchronizers[symbol].add_candle_data(candle)

                trades = self.historical_collectors[symbol].fetch_recent_trades(
                    limit=self.settings.recent_trades_limit,
                )

                for trade in trades:
                    self.csv_writers[symbol].write_trades(trade)
                    self.data_synchronizers[symbol].add_trade_data(trade)

                snapshot = self.historical_collectors[symbol].get_orderbook_snapshot(
                    depth=self.settings.orderbook_depth,
                )

                self.orderbook_managers[symbol].initialize_from_snapshot(snapshot)

                self.trading_logger.log_data_collection_stats(
                    symbol,
                    "historical",
                    len(candles) + len(trades),
                    0.0,
                )

            except Exception as e:
                self.error_handler.log_error_with_context(
                    e,
                    {"symbol": symbol, "operation": "initial_data_fetch"},
                )

        self.logger.info("Initial data fetch completed")

    def start_realtime_collection(self) -> None:
        self.logger.info("Starting real-time data collection...")

        self.ws_manager.start()

        for symbol in self.settings.symbols:
            self.ws_manager.subscribe_orderbook(symbol)
            self.ws_manager.subscribe_trades(symbol)

        self.logger.info("Real-time data collection started")

    def calculate_and_log_price_changes(self) -> None:
        for symbol in self.settings.symbols:
            try:
                price_change_5min = self.orderbook_managers[
                    symbol
                ].calculate_price_change(5)
                avg_price_change_5min = self.orderbook_managers[
                    symbol
                ].calculate_5min_average_change()

                price_change = PriceChange(
                    timestamp=datetime.now(timezone.utc),
                    symbol=symbol,
                    price=self.orderbook_managers[symbol].last_price,
                    price_change_5min=price_change_5min,
                    avg_price_change_5min=avg_price_change_5min,
                )

                self.csv_writers[symbol].write_price_changes(price_change)

                if abs(price_change_5min) > self.settings.price_change_threshold * 100:
                    self.trading_logger.log_price_anomaly(
                        symbol,
                        price_change.price,
                        price_change.price / (1 + price_change_5min / 100),
                        price_change_5min,
                    )

            except Exception as e:
                self.error_handler.log_error_with_context(
                    e,
                    {"symbol": symbol, "operation": "price_change_calculation"},
                )

    def run_periodic_tasks(self) -> None:
        try:
            self.calculate_and_log_price_changes()

            for writer in self.csv_writers.values():
                writer.flush_all_buffers()

            for synchronizer in self.data_synchronizers.values():
                synchronizer.clear_old_data(max_age_minutes=60)

            self._log_statistics()

        except Exception as e:
            self.error_handler.log_error_with_context(
                e,
                {"operation": "periodic_tasks"},
            )

    def _log_statistics(self) -> None:
        runtime = datetime.now(timezone.utc) - self.start_time

        self.logger.info(f"Application runtime: {runtime}")
        self.logger.info(f"WebSocket status: {self.ws_manager.get_connection_status()}")

        for symbol in self.settings.symbols:
            stats = self.orderbook_managers[symbol].get_order_book_stats()
            self.logger.info(
                f"{symbol} - Price: {stats['last_price']:.4f}, "
                f"Spread: {stats['spread']:.4f}, "
                f"Large orders: {stats['large_orders_count']}",
            )

        for symbol in self.settings.symbols:
            buffer_stats = self.csv_writers[symbol].get_buffer_stats()
            self.logger.info(f"{symbol} CSV buffers: {buffer_stats}")

    def stop(self) -> None:
        self.logger.info("Stopping application...")
        self.is_running = False

        self.ws_manager.stop()

        for writer in self.csv_writers.values():
            writer.close()

        self.trading_logger.log_connection_status("Application", "stopped")
        final_stats = self.trading_logger.get_stats()
        self.logger.info(f"Final statistics: {final_stats}")

        self.logger.info("Application stopped")

    def run(self) -> None:
        try:
            self.start_time = datetime.now(timezone.utc)
            self.is_running = True

            self.logger.info("Starting Bybit Trading Data Collection System")
            self.trading_logger.log_connection_status("Application", "started")

            self.initialize_symbols()

            self.fetch_initial_data()

            self.start_realtime_collection()

            last_periodic_run = time.time()
            periodic_interval = 30

            while self.is_running:
                try:
                    if not self.ws_manager.is_connected():
                        self.trading_logger.log_connection_status(
                            "WebSocket",
                            "disconnected",
                        )
                        time.sleep(5)
                        continue

                    current_time = time.time()
                    if current_time - last_periodic_run >= periodic_interval:
                        self.run_periodic_tasks()
                        last_periodic_run = current_time

                    time.sleep(1)

                except KeyboardInterrupt:
                    self.logger.info("Received keyboard interrupt")
                    break
                except Exception as e:
                    self.error_handler.log_error_with_context(
                        e,
                        {"operation": "main_loop"},
                    )
                    time.sleep(5)

        except Exception as e:
            self.error_handler.log_error_with_context(
                e,
                {"operation": "application_startup"},
            )
        finally:
            self.stop()


def signal_handler(signum, frame):
    print(f"\nReceived signal {signum}. Shutting down gracefully...")
    sys.exit(0)


def main():
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    app = BybitTradingApp()
    app.run()


if __name__ == "__main__":
    main()
