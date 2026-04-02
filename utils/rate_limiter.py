"""
Centralized Rate Limiter for API Calls

Provides:
- Per-API rate limiting with configurable delays
- Exponential backoff retry logic for 429/503 errors
- Daily quota tracking (e.g., Google CSE 100/day limit)
- Request timing enforcement

Usage:
    from utils.rate_limiter import get_rate_limiter

    limiter = get_rate_limiter()

    # Wrap API call with rate limiting
    result = limiter.call('loc', lambda: api.search(query))

    # With arguments
    result = limiter.call('google_cse', lambda: api.search(query, limit=10))
"""

import time
import logging
from typing import Callable, Any, Dict
from dataclasses import dataclass
import requests

logger = logging.getLogger(__name__)


@dataclass
class APILimits:
    """Rate limit configuration for an API"""
    min_delay: float  # Minimum seconds between requests
    max_retries: int  # Maximum retry attempts on 429/503
    daily_limit: int = None  # Optional daily request limit


class RateLimiter:
    """
    Centralized rate limiter with retry logic.

    Manages rate limits for multiple APIs with different requirements.
    """

    def __init__(self):
        # Per-API rate limit configurations
        self.limits = {
            'loc': APILimits(min_delay=2.0, max_retries=3),  # LoC is strict - 2s delay
            'google_cse': APILimits(min_delay=0.5, max_retries=3, daily_limit=100),
            'wikimedia': APILimits(min_delay=0.5, max_retries=3),
            'wikipedia': APILimits(min_delay=0.5, max_retries=3),
            'default': APILimits(min_delay=0.5, max_retries=3)
        }

        # Track last request time per API
        self.last_request: Dict[str, float] = {}

        # Track daily request count per API
        self.request_count: Dict[str, int] = {}

    def call(self, api_name: str, func: Callable, *args, **kwargs) -> Any:
        """
        Execute API call with rate limiting and retry logic.

        Args:
            api_name: API identifier ('loc', 'google_cse', 'wikimedia', etc.)
            func: Callable to execute (typically a lambda wrapping the API call)
            *args: Positional arguments for func
            **kwargs: Keyword arguments for func

        Returns:
            Result from func()

        Raises:
            Exception: If all retry attempts fail

        Example:
            result = limiter.call('loc', lambda: api.search(query, limit=5))
        """
        limits = self.limits.get(api_name, self.limits['default'])

        # Check daily quota if applicable
        if limits.daily_limit:
            count = self.request_count.get(api_name, 0)
            if count >= limits.daily_limit:
                logger.warning(
                    f"{api_name} daily limit reached: {count}/{limits.daily_limit}"
                )
                return [] if api_name in ['google_cse', 'loc', 'wikimedia'] else None

        # Enforce minimum delay since last request
        if api_name in self.last_request:
            elapsed = time.time() - self.last_request[api_name]
            if elapsed < limits.min_delay:
                sleep_time = limits.min_delay - elapsed
                logger.debug(f"{api_name} rate limit: sleeping {sleep_time:.2f}s")
                time.sleep(sleep_time)

        # Retry loop with exponential backoff
        last_exception = None
        for attempt in range(limits.max_retries):
            try:
                # Execute the function
                result = func(*args, **kwargs)

                # Update tracking on success
                self.last_request[api_name] = time.time()
                self.request_count[api_name] = self.request_count.get(api_name, 0) + 1

                return result

            except requests.exceptions.HTTPError as e:
                last_exception = e

                # Retry on rate limit or service unavailable
                if e.response.status_code in [429, 503]:
                    wait = min(2 ** attempt, 10)  # Exponential: 1s, 2s, 4s, 8s, 10s max
                    logger.warning(
                        f"{api_name} rate limit (attempt {attempt + 1}/{limits.max_retries}), "
                        f"retry in {wait}s"
                    )
                    time.sleep(wait)
                else:
                    # Non-retryable HTTP error
                    raise

            except Exception as e:
                # Non-HTTP exceptions are not retried
                logger.error(f"{api_name} error: {e}")
                raise

        # All retries exhausted
        raise Exception(
            f"{api_name} failed after {limits.max_retries} retries: {last_exception}"
        )

    def reset_daily_counts(self):
        """Reset daily request counters (call at midnight or on demand)"""
        self.request_count = {}
        logger.info("Rate limiter daily counts reset")

    def get_stats(self) -> Dict[str, int]:
        """Get current request counts per API"""
        return dict(self.request_count)


# Singleton instance
_rate_limiter = None


def get_rate_limiter() -> RateLimiter:
    """Get the global RateLimiter instance"""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def test_rate_limiter():
    """Test the rate limiter with mock API calls"""
    limiter = get_rate_limiter()

    print("Testing rate limiter...")

    # Test basic delay enforcement
    print("\n1. Testing min_delay enforcement (2.0s for LoC):")
    start = time.time()
    for i in range(3):
        result = limiter.call('loc', lambda: f"LoC call {i + 1}")
        print(f"   {result} (elapsed: {time.time() - start:.2f}s)")

    # Test retry logic (simulate 429 error)
    print("\n2. Testing retry logic:")
    attempt_count = [0]

    def mock_api_with_retry():
        attempt_count[0] += 1
        if attempt_count[0] < 3:
            # Simulate 429 error
            response = requests.Response()
            response.status_code = 429
            raise requests.exceptions.HTTPError(response=response)
        return "Success after retries"

    try:
        result = limiter.call('wikimedia', mock_api_with_retry)
        print(f"   {result}")
    except Exception as e:
        print(f"   Failed: {e}")

    # Test daily quota
    print("\n3. Testing daily quota (Google CSE 100/day):")
    limiter.request_count['google_cse'] = 99
    result1 = limiter.call('google_cse', lambda: "Query 100")
    print(f"   Query 100: {result1}")
    result2 = limiter.call('google_cse', lambda: "Query 101 (should be blocked)")
    print(f"   Query 101: {result2}")

    # Stats
    print("\n4. Request stats:")
    stats = limiter.get_stats()
    for api, count in stats.items():
        print(f"   {api}: {count} requests")

    print("\n✓ Rate limiter test complete")


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    test_rate_limiter()
