from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="allow",
    )

    symbols: list[str] = Field(
        default=["ETHUSDT", "SOLUSDT"],
        description="Trading symbols to collect",
    )
    category: str = Field(
        default="spot",
        description="Bybit category (spot, linear, inverse)",
    )

    base_url: str = Field(
        default="https://api.bybit.com",
        description="REST API base URL",
        alias="BASE_URL",
    )
    websocket_url: str = Field(
        default="wss://stream.bybit.com/v5/public/spot",
        description="WebSocket URL",
        alias="WEBSOCKET_URL",
    )

    rate_limit_requests: int = Field(default=20, description="Max requests per period")
    rate_limit_period: int = Field(
        default=30,
        description="Rate limit period in seconds",
    )

    orderbook_depth: int = Field(default=25, description="Order book depth")
    historical_candles_limit: int = Field(
        default=120,
        description="Historical candles limit",
    )
    recent_trades_limit: int = Field(default=200, description="Recent trades limit")
    candle_interval: str = Field(default="5", description="Candle interval in minutes")

    websocket_reconnect_attempts: int = Field(
        default=3,
        description="Max reconnection attempts",
        alias="WEBSOCKET_RECONNECT_ATTEMPTS",
    )
    websocket_reconnect_delay: float = Field(
        default=5.0,
        description="Reconnection delay in seconds",
        alias="WEBSOCKET_RECONNECT_DELAYS",
    )
    websocket_ping_interval: int = Field(
        default=30,
        description="WebSocket ping interval in seconds",
        alias="WEBSOCKET_PING_INTERVAL",
    )

    large_order_threshold: float = Field(
        default=1000.0,
        description="Large order volume threshold",
    )
    price_change_threshold: float = Field(
        default=0.01,
        description="Price change alert threshold (1%)",
    )

    data_directory: str = Field(
        default="data",
        description="Data storage directory",
        alias="DATA_DIRECTORY",
    )
    log_level: str = Field(default="INFO", description="Logging level")

    csv_buffer_size: int = Field(
        default=200,
        description="CSV buffer size before flush",
    )
    csv_flush_interval: int = Field(
        default=10,
        description="CSV flush interval in seconds",
    )


settings = Settings()
