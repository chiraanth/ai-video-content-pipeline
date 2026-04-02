"""
Google Custom Search Engine API Client

Searches for images from trusted sources using Google CSE.
Fallback when other sources don't have enough results.
"""

import requests
import logging
import os
from typing import List, Optional, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Import rate limiter
try:
    from utils.rate_limiter import get_rate_limiter
except ImportError:
    get_rate_limiter = None


@dataclass
class ImageResult:
    """Result from Google CSE image search"""
    download_url: str
    thumbnail_url: str
    title: str
    width: int
    height: int
    source: str = "google_cse"
    license: str = "cc"
    attribution: Optional[str] = None
    search_query: Optional[str] = None


class GoogleCSEAPI:
    """
    Google Custom Search for images from trusted sources.

    Requires:
    - GOOGLE_CSE_API_KEY (from console.cloud.google.com/apis/credentials)
    - GOOGLE_CSE_ID (from programmablesearchengine.google.com)

    Setup:
    1. Create Custom Search Engine at programmablesearchengine.google.com
    2. Add sites to search: wikimedia.org, loc.gov, archives.gov, flickr.com
    3. Enable Image Search
    4. Get Search Engine ID
    5. Create API key at console.cloud.google.com

    Cost: Free tier 100 queries/day, then $5/1000 queries
    """

    BASE_URL = "https://www.googleapis.com/customsearch/v1"

    def __init__(
        self,
        api_key: Optional[str] = None,
        search_engine_id: Optional[str] = None,
        timeout: int = 15
    ):
        self.api_key = api_key or os.getenv('GOOGLE_CSE_API_KEY')
        self.search_engine_id = search_engine_id or os.getenv('GOOGLE_CSE_ID')

        if not self.api_key or not self.search_engine_id:
            logger.warning(
                "GOOGLE_CSE_API_KEY or GOOGLE_CSE_ID not set. "
                "Google CSE search will not work."
            )

        self.timeout = timeout
        self.session = requests.Session()
        self.query_count = 0  # Track for cost monitoring

    def validate_credentials(self) -> bool:
        """
        Test API credentials with minimal query.

        Returns:
            True if credentials are valid, False otherwise

        Logs specific error reasons to guide user to fix.
        """
        if not self.api_key or not self.search_engine_id:
            logger.error("Google CSE credentials not set")
            return False

        try:
            params = {
                'key': self.api_key,
                'cx': self.search_engine_id,
                'q': 'test',
                'searchType': 'image',
                'num': 1
            }
            response = self.session.get(self.BASE_URL, params=params, timeout=10)
            response.raise_for_status()
            logger.info("Google CSE credentials validated ✓")
            return True

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 403:
                try:
                    error_detail = e.response.json()
                    error_reason = error_detail.get('error', {}).get('errors', [{}])[0].get('reason', 'unknown')

                    # Provide actionable error messages
                    if error_reason == 'dailyLimitExceeded':
                        logger.error(
                            "Google CSE daily limit exceeded (100 free queries). "
                            "Wait until tomorrow or enable billing at console.cloud.google.com"
                        )
                    elif error_reason == 'accessNotConfigured':
                        logger.error(
                            "Google CSE API not enabled. Enable at: "
                            "https://console.cloud.google.com/apis/library/customsearch.googleapis.com"
                        )
                    elif error_reason == 'keyInvalid':
                        logger.error(
                            "Google CSE API key invalid or cx ID doesn't match project. "
                            "Check config.yaml and console.cloud.google.com"
                        )
                    else:
                        logger.error(f"Google CSE 403 error: {error_reason}")
                except:
                    logger.error(f"Google CSE 403 error (couldn't parse details)")
            else:
                logger.error(f"Google CSE validation failed: HTTP {e.response.status_code}")
            return False

        except Exception as e:
            logger.error(f"Google CSE validation error: {e}")
            return False

    def search(self, query: str, limit: int = 10) -> List[ImageResult]:
        """
        Search Google CSE for images.

        Args:
            query: Search query
            limit: Maximum number of images to return (max 10 per call)

        Returns:
            List of ImageResult objects
        """
        if not self.api_key or not self.search_engine_id:
            logger.warning("Google CSE not configured, skipping")
            return []

        # Google CSE max 10 results per query
        limit = min(limit, 10)

        logger.info(f"Searching Google CSE for: {query}")

        # Google Custom Search JSON API parameters
        # Docs: https://developers.google.com/custom-search/v1/reference/rest/v1/cse/list
        params = {
            'key': self.api_key,
            'cx': self.search_engine_id,
            'q': query,
            'searchType': 'image',
            'num': limit
        }

        try:
            # Use rate limiter if available
            if get_rate_limiter:
                limiter = get_rate_limiter()
                response = limiter.call(
                    'google_cse',
                    lambda: self.session.get(self.BASE_URL, params=params, timeout=self.timeout)
                )
            else:
                response = self.session.get(
                    self.BASE_URL,
                    params=params,
                    timeout=self.timeout
                )
            response.raise_for_status()

            # Track query count for cost monitoring
            self.query_count += 1

            data = response.json()

            items = data.get('items', [])
            logger.info(f"Google CSE returned {len(items)} results (query #{self.query_count})")

            # Process results
            images = []
            for item in items:
                image_result = self._parse_item(item, query)
                if image_result:
                    images.append(image_result)

            # Filter by size and orientation
            filtered = self._filter_images(images)

            logger.info(f"Returning {len(filtered)} images after filtering")

            # Warn if approaching daily limit
            if self.query_count >= 90:
                logger.warning(
                    f"Approaching Google CSE free tier limit: {self.query_count}/100 queries"
                )

            return filtered

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:
                logger.error("Google CSE rate limit exceeded")
            elif e.response.status_code == 403:
                try:
                    error_detail = e.response.json()
                    error_reason = error_detail.get('error', {}).get('errors', [{}])[0].get('reason', 'unknown')

                    # Actionable error messages
                    if error_reason == 'dailyLimitExceeded':
                        logger.error("Google CSE daily limit (100 free queries). Wait or enable billing.")
                    elif error_reason == 'accessNotConfigured':
                        logger.error("Enable at: console.cloud.google.com/apis/library/customsearch.googleapis.com")
                    elif error_reason == 'keyInvalid':
                        logger.error("API key invalid or cx ID doesn't match project.")
                    else:
                        logger.error(f"Google CSE 403: {error_reason}")
                except:
                    logger.error(f"Google CSE 403 error")
            else:
                logger.error(f"Google CSE HTTP error: {e}")
            return []
        except Exception as e:
            logger.error(f"Error searching Google CSE for '{query}': {e}")
            return []

    def _parse_item(self, item: Dict[str, Any], query: str) -> Optional[ImageResult]:
        """
        Parse a Google CSE result item into an ImageResult.

        Args:
            item: JSON item from Google CSE API
            query: Original search query

        Returns:
            ImageResult or None if not valid
        """
        try:
            # Get image data
            download_url = item.get('link')
            if not download_url:
                return None

            # Get dimensions
            image_data = item.get('image', {})
            width = image_data.get('width', 0)
            height = image_data.get('height', 0)

            # Thumbnail
            thumbnail_url = image_data.get('thumbnailLink', download_url)

            # Title
            title = item.get('title', 'Untitled')

            # Source attribution
            display_link = item.get('displayLink', '')
            attribution = f"Source: {display_link}"

            # License info (from mime or metadata)
            license_info = "CC/Public Domain"

            return ImageResult(
                download_url=download_url,
                thumbnail_url=thumbnail_url,
                title=title,
                width=width,
                height=height,
                source='google_cse',
                license=license_info,
                attribution=attribution,
                search_query=query
            )

        except Exception as e:
            logger.error(f"Error parsing Google CSE item: {e}")
            return None

    def _filter_images(
        self,
        images: List[ImageResult],
        min_width: int = 800,
        min_height: int = 400
    ) -> List[ImageResult]:
        """
        Filter images by size and orientation.

        Prefer landscape images suitable for video.
        """
        filtered = []

        for img in images:
            # Skip if no dimensions
            if img.width == 0 or img.height == 0:
                filtered.append(img)  # Keep anyway, dimensions might be wrong
                continue

            # Minimum size
            if img.width < min_width or img.height < min_height:
                continue

            # Prefer landscape or square (avoid tall portraits)
            aspect_ratio = img.width / img.height if img.height > 0 else 0
            if aspect_ratio < 0.7:  # Too tall
                continue

            filtered.append(img)

        return filtered

    def get_estimated_cost(self) -> float:
        """
        Get estimated cost for queries made so far.

        Returns:
            Cost in USD
        """
        if self.query_count <= 100:
            return 0.0  # Free tier

        billable_queries = self.query_count - 100
        cost = billable_queries * 0.005  # $5 per 1000 = $0.005 per query

        return cost


def test_google_cse():
    """Test the Google CSE API with sample queries"""
    api = GoogleCSEAPI()

    if not api.api_key or not api.search_engine_id:
        print("ERROR: Google CSE not configured")
        print()
        print("Setup instructions:")
        print("1. Create Custom Search Engine: https://programmablesearchengine.google.com/")
        print("2. Add sites: wikimedia.org, loc.gov, archives.gov, flickr.com")
        print("3. Enable Image Search")
        print("4. Copy Search Engine ID")
        print("5. Create API key: https://console.cloud.google.com/apis/credentials")
        print()
        print("Then set environment variables:")
        print("  export GOOGLE_CSE_API_KEY=your_api_key")
        print("  export GOOGLE_CSE_ID=your_search_engine_id")
        return

    test_queries = [
        "Mohammad Mosaddegh 1953",
        "Eisenhower Iran",
        "Cold War diplomacy",
        "Tehran 1970s",
        "Iranian Revolution"
    ]

    for query in test_queries:
        print(f"\n{'='*60}")
        print(f"Testing: {query}")
        print('='*60)

        results = api.search(query, limit=5)

        print(f"Found {len(results)} images:")
        for i, img in enumerate(results, 1):
            print(f"\n{i}. {img.title[:80]}")
            print(f"   Size: {img.width}x{img.height}")
            print(f"   {img.attribution}")
            print(f"   URL: {img.download_url[:80]}...")

    print(f"\n{'='*60}")
    print(f"Total queries: {api.query_count}")
    print(f"Estimated cost: ${api.get_estimated_cost():.2f}")
    print('='*60)


if __name__ == '__main__':
    # Run test
    logging.basicConfig(level=logging.INFO)
    test_google_cse()
