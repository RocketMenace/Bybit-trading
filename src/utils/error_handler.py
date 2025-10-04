import time
import logging
from functools import wraps
from typing import Callable, Any, Dict

import requests
from pybit.exceptions import InvalidRequestError, FailedRequestError


class ErrorHandler:
    def __init__(self, logger: logging.Logger | None = None):
        self.logger = logger or logging.getLogger(__name__)
        self.retry_counts: Dict[str, int] = {}

    def handle_rate_limit(self, exception: Exception, max_retries: int = 3) -> bool:
        if isinstance(exception, (requests.exceptions.HTTPError, FailedRequestError)):
            if hasattr(exception, "response") and exception.response is not None:
                if exception.response.status_code == 429:
                    retry_after = self._extract_retry_after(exception.response)
                    self.logger.warning(
                        f"Rate limited. Waiting {retry_after} seconds...",
                    )
                    time.sleep(retry_after)
                    return True

        return False

    def _extract_retry_after(self, response) -> int:
        try:
            retry_after = response.headers.get("Retry-After", "1")
            return int(retry_after)
        except (ValueError, TypeError):
            return 1

    def handle_websocket_disconnect(self, exception: Exception) -> bool:
        if isinstance(exception, (ConnectionError, OSError, BrokenPipeError)):
            self.logger.warning(f"WebSocket disconnected: {exception}")
            return True

        return False

    def retry_with_backoff(
        self,
        func: Callable,
        max_retries: int = 3,
        backoff_factor: float = 1.0,
        exceptions: tuple = (Exception,),
    ) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_retries:
                        self.logger.error(
                            f"Max retries ({max_retries}) exceeded for {func.__name__}: {e}",
                        )
                        raise e

                    if self.handle_rate_limit(e):
                        continue
                    if self.handle_websocket_disconnect(e):
                        continue

                    delay = backoff_factor * (2**attempt)
                    self.logger.warning(
                        f"Attempt {attempt + 1} failed for {func.__name__}: {e}. "
                        f"Retrying in {delay:.2f} seconds...",
                    )
                    time.sleep(delay)

            raise last_exception

        return wrapper

    def handle_api_error(self, exception: Exception, context: str = "") -> None:
        if isinstance(exception, InvalidRequestError):
            self.logger.error(f"Invalid API request{context}: {exception}")
        elif isinstance(exception, FailedRequestError):
            self.logger.error(f"API request failed{context}: {exception}")
        elif isinstance(exception, requests.exceptions.ConnectionError):
            self.logger.error(f"Connection error{context}: {exception}")
        elif isinstance(exception, requests.exceptions.Timeout):
            self.logger.error(f"Request timeout{context}: {exception}")
        else:
            self.logger.error(f"Unexpected error{context}: {exception}")

    def log_error_with_context(
        self,
        exception: Exception,
        context: dict,
        level: int = logging.ERROR,
    ) -> None:
        context_str = ", ".join(f"{k}={v}" for k, v in context.items())
        self.logger.log(level, f"Error in {context_str}: {exception}")

    def create_safe_function(
        self,
        func: Callable,
        default_return: Any = None,
        exceptions: tuple = (Exception,),
    ) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except exceptions as e:
                self.logger.error(f"Error in {func.__name__}: {e}")
                return default_return

        return wrapper

    def track_retry_count(self, func_name: str) -> int:
        if func_name not in self.retry_counts:
            self.retry_counts[func_name] = 0
        self.retry_counts[func_name] += 1
        return self.retry_counts[func_name]

    def reset_retry_count(self, func_name: str) -> None:
        if func_name in self.retry_counts:
            self.retry_counts[func_name] = 0

    def get_retry_stats(self) -> Dict[str, int]:
        return self.retry_counts.copy()
