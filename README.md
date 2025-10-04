# Bybit Trading Data Collection System

A professional Python trading data collection system for Bybit exchange that follows object-oriented principles and design patterns. This system provides real-time order book tracking, historical data fetching, and structured CSV output for analysis.

## 🚀 Features

### Core Functionality
- **Real-time Order Book Tracking** with WebSocket connections
- **Historical Data Fetching** (candles + trades) via REST API
- **Structured CSV Output** for analysis with millisecond precision
- **Multi-symbol Support** (ETHUSDT, SOLUSDT)
- **Automatic Reconnection** and error handling
- **Rate Limiting** compliance (429 error handling)

### Technical Specifications
- **Official Bybit Python SDK v5** integration
- **Object-Oriented Design** with clean architecture
- **Design Patterns** implementation (Observer, Factory, Strategy, Singleton)
- **Millisecond Precision** timestamps
- **Comprehensive Logging** and error handling
- **Thread-safe** data processing

## 📁 Project Structure

```
Bybit-trading/
├── src/
│   ├── collectors/           # Data collection classes
│   │   ├── base_collector.py
│   │   ├── bybit_collector.py
│   │   └── websocket_manager.py
│   ├── models/              # Data models
│   │   └── market_data.py
│   ├── processors/          # Data processing
│   │   ├── orderbook_manager.py
│   │   ├── data_writer.py
│   │   └── data_synchronizer.py
│   ├── config/             # Configuration
│   │   └── settings.py
│   └── utils/              # Utilities
│       ├── error_handler.py
│       └── logger.py
├── data/                   # CSV output directory
├── logs/                   # Log files
├── main.py                 # Main application entry point
├── test_system.py          # Comprehensive test suite
├── generate_sample_data.py # Sample data generator
└── README.md
```

## 🛠️ Installation

### Prerequisites
- Python 3.12+
- Poetry (recommended) or pip

### Setup
1. **Clone the repository:**
   ```bash
   git clone <repository-url>
   cd Bybit-trading
   ```

2. **Install dependencies:**
   ```bash
   # Using Poetry (recommended)
   poetry install

   # Or using pip
   pip install -r requirements.txt
   ```

3. **Create data directories:**
   ```bash
   mkdir -p data logs
   ```

## 🚀 Quick Start

### 1. Run the Main Application
```bash
# Using Poetry
poetry run python main.py

# Or directly
python main.py
```

### 2. Run Tests
```bash
# Run comprehensive test suite
python test_system.py
```

### 3. Generate Sample Data
```bash
# Generate sample data for testing
python generate_sample_data.py
```

## 📊 Data Output

The system generates structured CSV files in the `data/` directory:

### Order Book Changes
```csv
timestamp,symbol,update_id,price,side,volume,prev_price,price_change
2024-05-15 14:30:00.123,ETHUSDT,12345,3500.5,BID,10.5,3500.0,0.5
```

### Price Changes
```csv
timestamp,symbol,price,price_change_5min,avg_price_change_5min
2024-05-15 14:30:00.123,ETHUSDT,3500.5,0.8,0.3
```

### Trades Data
```csv
timestamp,symbol,price,quantity,side,trade_id
2024-05-15 14:30:00.123,ETHUSDT,3500.5,1.2,Buy,123456
```

### Candlestick Data
```csv
timestamp,symbol,open,high,low,close,volume,interval
2024-05-15 14:30:00.123,ETHUSDT,3500.0,3501.0,3499.5,3500.5,100.0,1
```

## 🔍 Data Collection for Order Impact Analysis

### Как вы организовали сбор данных, пригодных для анализа влияния заявок на цену

#### Описание структуры сохраненных данных (почему именно такая структура)

**1. Структура данных Order Book:**
```csv
timestamp,symbol,update_id,price,side,volume,prev_price,price_change
```

**Обоснование структуры:**
- **`timestamp`** - Миллисекундная точность для анализа временных последовательностей
- **`symbol`** - Идентификация торговой пары для мультисимвольного анализа
- **`update_id`** - Уникальный идентификатор обновления для отслеживания последовательности
- **`price`** - Точная цена заявки для анализа ценового воздействия
- **`side`** - Направление заявки (Buy/Sell) для анализа асимметрии
- **`volume`** - Объем заявки для анализа влияния размера на цену
- **`prev_price`** - Предыдущая цена для расчета изменений
- **`price_change`** - Изменение цены для прямого анализа воздействия

**2. Архитектурные решения:**

**Object-Oriented Design:**
```python
class OrderBookUpdate(BaseModel):
    timestamp: datetime
    symbol: str
    update_id: int
    price: float
    side: Side
    volume: float
    prev_price: Optional[float] = None
    price_change: Optional[float] = None
```

**Почему такая структура:**
- **Pydantic модели** - Автоматическая валидация и сериализация
- **Типизация** - Предотвращение ошибок в анализе
- **Расширяемость** - Легко добавить новые поля для анализа

**3. Обработка данных:**

**Snapshot vs Incremental Updates:**
```python
# Полный снимок order book каждые несколько секунд
snapshot = OrderBookSnapshot(
    timestamp=datetime.now(timezone.utc),
    symbol=symbol_name,
    update_id=update_id,
    bids=bids_dict,  # {price: volume}
    asks=asks_dict   # {price: volume}
)
```

**Преимущества подхода:**
- **Полная картина** - Все уровни order book для анализа глубины рынка
- **Консистентность** - Синхронизированные данные bid/ask
- **Анализ воздействия** - Возможность отследить влияние заявок на все уровни

#### Что упростило/затруднило сбор данных для анализа по комментарию трейдера

**✅ Что упростило сбор данных:**

**1. Использование официального SDK:**
```python
from pybit.unified_trading import WebSocket
# Автоматическая обработка протокола WebSocket
# Встроенная обработка ошибок и переподключений
```

**2. Структурированные данные от Bybit:**
```json
{
  "s": "ETHUSDT",
  "b": [["4482.13", "7.04806"], ["4482.12", "0.23"]],
  "a": [["4482.14", "4.07981"], ["4482.15", "0.55743"]],
  "u": 26594146,
  "seq": 141514969777
}
```

**3. Автоматическая обработка форматов:**
```python
# Обработка Unix timestamp и ISO форматов
if isinstance(timestamp_value, (int, float)):
    timestamp = datetime.fromtimestamp(timestamp_value / 1000, tz=timezone.utc)
else:
    timestamp = datetime.fromisoformat(timestamp_str)
```

**4. Дедупликация данных:**
```python
# Предотвращение обработки дубликатов
if prev_update_id and prev_update_id == update_id:
    continue
```

**❌ Что затруднило сбор данных:**

**1. Сложность WebSocket протокола:**
- **Проблема**: Неправильные topic форматы для spot trading
- **Решение**: Использование прямых подписок вместо convenience методов
```python
# Неправильно: self.ws.orderbook_stream()
# Правильно: self.ws.subscribe(f"orderbook.25.{symbol}")
```

**2. Обработка различных форматов timestamp:**
- **Проблема**: Unix milliseconds, seconds, ISO strings
- **Решение**: Универсальный парсер с fallback логикой

**3. Управление состоянием order book:**
- **Проблема**: Snapshot vs incremental updates
- **Решение**: Полная замена состояния при каждом snapshot

**4. Синхронизация данных:**
- **Проблема**: Разные потоки данных (order book, trades, candles)
- **Решение**: Централизованный менеджер синхронизации

**5. Производительность и rate limiting:**
- **Проблема**: Ограничения API и высокая частота обновлений
- **Решение**: Буферизация, дедупликация, настраиваемые лимиты

**📈 Результат для анализа:**

**Данные готовы для анализа:**
- **Влияние размера заявки на цену** - `volume` vs `price_change`
- **Асимметрия bid/ask** - Анализ `side` и `volume`
- **Временные паттерны** - `timestamp` с миллисекундной точностью
- **Глубина рынка** - Полные snapshots order book
- **Корреляция с трейдами** - Синхронизированные данные

**Пример анализа:**
```python
# Анализ влияния крупных заявок
large_orders = df[df['volume'] > 1000]
price_impact = large_orders.groupby('side')['price_change'].mean()
```

## 🏗️ Architecture

### Design Patterns Implemented

#### 1. Observer Pattern
- **Real-time data updates** through callback mechanisms
- **WebSocket event handling** with multiple observers
- **Order book change notifications**

#### 2. Strategy Pattern
- **Different data collection methods** (historical vs real-time)
- **Multiple data processing strategies**
- **Configurable analysis algorithms**

#### 3. Factory Pattern
- **Data processor creation** based on symbol type
- **Collector instantiation** with proper configuration
- **Writer factory** for different output formats

#### 4. Singleton Pattern
- **Configuration management** (Settings class)
- **Global error handler** instance
- **Centralized logging** configuration

### Core Classes

#### DataCollector (Abstract Base Class)
```python
class DataCollector(ABC):
    def fetch_historical_data(self, interval: str, limit: int) -> List[CandleData]
    def fetch_recent_trades(self, limit: int) -> List[TradeData]
    def get_orderbook_snapshot(self, depth: int) -> OrderBookSnapshot
    def start_realtime_stream(self) -> None
    def stop_realtime_stream(self) -> None
```

#### OrderBookManager
```python
class OrderBookManager:
    def apply_update(self, update: OrderBookUpdate)
    def calculate_price_change(self, period_minutes: int) -> float
    def detect_large_orders(self, threshold: float) -> List[LargeOrder]
    def get_order_book_stats(self) -> Dict[str, Any]
```

#### WebSocketManager
```python
class WebSocketManager:
    def subscribe_orderbook(self, symbol: str) -> None
    def subscribe_trades(self, symbol: str) -> None
    def add_callback(self, event_type: str, callback: Callable) -> None
    def start(self) -> None
    def stop(self) -> None
```

## ⚙️ Configuration

Configuration is managed through the `Settings` class with environment variable support:

```python
# config/settings.py
SYMBOLS = ["ETHUSDT", "SOLUSDT"]
CATEGORY = "spot"
REST_BASE_URL = "https://api.bybit.com"
WEBSOCKET_URL = "wss://stream.bybit.com/v5/public/spot"

# Rate limiting
RATE_LIMIT_REQUESTS = 50
RATE_LIMIT_PERIOD = 10  # seconds

# Data collection settings
ORDERBOOK_DEPTH = 50
HISTORICAL_CANDLES_LIMIT = 240
RECENT_TRADES_LIMIT = 500
```

### Environment Variables
Create a `.env` file to override default settings:
```env
SYMBOLS=ETHUSDT,SOLUSDT
LOG_LEVEL=INFO
DATA_DIRECTORY=data
LARGE_ORDER_THRESHOLD=1000.0
```

## 🔧 Error Handling & Logging

### Comprehensive Error Handling
- **Rate limiting** (429 errors) with automatic retry
- **WebSocket disconnection** with exponential backoff
- **API errors** with detailed logging
- **Data validation** and type checking

### Logging Format
```
[2024-05-15 14:30:00] INFO: 12 large orderbook changes detected for ETHUSDT
[2024-05-15 14:30:05] WARN: Price deviation exceeded 3x average for SOLUSDT
[2024-05-15 14:30:10] ERROR: WebSocket connection lost, attempting reconnection...
```

### Error Recovery
- **Automatic reconnection** for WebSocket connections
- **Retry mechanisms** with exponential backoff
- **Graceful degradation** when services are unavailable
- **Data integrity** checks and validation

## 📈 Data Analysis Features

### Order Book Analysis
- **Real-time spread calculation**
- **Market depth analysis**
- **Large order detection**
- **Price impact estimation**

### Price Movement Tracking
- **5-minute price change calculation**
- **Average price change over time**
- **Volatility analysis**
- **Anomaly detection**

### Data Synchronization
- **Timestamp alignment** across data streams
- **Correlation analysis** between price and volume
- **Statistical analysis** of market behavior
- **Data quality monitoring**

## 🧪 Testing

### Test Suite
The comprehensive test suite covers:
- **Historical data collection**
- **Order book management**
- **CSV data writing**
- **Data synchronization**
- **Error handling**

### Running Tests
```bash
# Run all tests
python test_system.py

# Expected output:
# ✅ Historical Data Collection Test PASSED
# ✅ Order Book Management Test PASSED
# ✅ CSV Data Writing Test PASSED
# ✅ Data Synchronization Test PASSED
# ✅ Error Handling Test PASSED
```

### Sample Data Generation
Generate realistic sample data for testing:
```bash
python generate_sample_data.py
```

## 🚀 Performance

### Optimizations
- **Buffered CSV writing** to reduce I/O operations
- **Efficient data structures** for order book management
- **Thread-safe operations** for concurrent data processing
- **Memory management** with configurable buffer sizes

### Scalability
- **Multi-symbol support** with independent processing
- **Configurable buffer sizes** for different workloads
- **Efficient WebSocket management** with connection pooling
- **Modular architecture** for easy extension

## 📋 Requirements

### Dependencies
- **pybit** (>=5.12.0) - Official Bybit Python SDK
- **pydantic** - Data validation and settings management
- **requests** - HTTP client for REST API calls
- **websocket-client** - WebSocket client for real-time data

### System Requirements
- **Python 3.12+**
- **Memory**: 512MB minimum, 1GB recommended
- **Storage**: 100MB for logs, variable for data files
- **Network**: Stable internet connection for real-time data

## 🔒 Security & Best Practices

### Security
- **No API keys required** for public endpoints
- **Input validation** for all data
- **Safe error handling** without information leakage
- **Rate limiting** compliance

### Best Practices
- **Type hints** throughout the codebase
- **Comprehensive logging** for debugging
- **Error handling** with graceful degradation
- **Documentation** for all public methods
- **Testing** with realistic scenarios

## 🤝 Contributing

### Development Setup
1. Fork the repository
2. Create a feature branch
3. Install development dependencies:
   ```bash
   poetry install --with dev
   ```
4. Run tests and linting:
   ```bash
   poetry run ruff check .
   poetry run mypy src/
   poetry run python test_system.py
   ```

### Code Style
- **Black** for code formatting
- **Ruff** for linting
- **MyPy** for type checking
- **Pydantic** for data validation

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

### Common Issues

#### WebSocket Connection Issues
```bash
# Check network connectivity
ping api.bybit.com

# Verify firewall settings
# Ensure port 443 is open for HTTPS/WSS
```

#### Rate Limiting
```bash
# Adjust rate limiting settings in config
RATE_LIMIT_REQUESTS = 30  # Reduce from 50
RATE_LIMIT_PERIOD = 10    # Keep at 10 seconds
```

#### Data Directory Permissions
```bash
# Ensure write permissions
chmod 755 data/
chmod 755 logs/
```

### Getting Help
- **Check logs** in the `logs/` directory
- **Run tests** to verify system functionality
- **Review configuration** in `src/config/settings.py`
- **Check Bybit API status** at https://status.bybit.com/

## 🎯 Future Enhancements

### Planned Features
- **Database integration** (PostgreSQL, InfluxDB)
- **Real-time alerts** and notifications
- **Advanced analytics** and machine learning
- **Web dashboard** for monitoring
- **Additional exchanges** support
- **Backtesting framework**

### Performance Improvements
- **Async/await** support for better concurrency
- **Data compression** for storage optimization
- **Caching layer** for frequently accessed data
- **Load balancing** for multiple API endpoints

---

**Built with ❤️ for the trading community**

*This system is designed for educational and research purposes. Please ensure compliance with Bybit's terms of service and applicable regulations.*