"""
Library of Congress API Client

Searches Library of Congress photo collections.
Excellent for US historical content.
"""

import requests
import logging
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from urllib.parse import quote, urljoin

logger = logging.getLogger(__name__)

# Import rate limiter
try:
    from utils.rate_limiter import get_rate_limiter
except ImportError:
    get_rate_limiter = None


@dataclass
class ImageResult:
    """Result from LoC image search"""
    download_url: str
    thumbnail_url: str
    title: str
    width: int
    height: int
    source: str = "loc"
    license: str = "public_domain"
    attribution: Optional[str] = None
    search_query: Optional[str] = None


class LibraryOfCongressAPI:
    """
    Search Library of Congress collections for historical images.

    Best for:
    - US presidents, politicians, diplomats
    - US military and intelligence
    - Cold War era events
    - American diplomacy and foreign policy
    """

    BASE_URL = "https://www.loc.gov"
    SEARCH_ENDPOINT = "/search/"

    def __init__(self, timeout: int = 20, max_retries: int = 3):
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'AI-Video-Pipeline/1.0 (Educational project)'
        })

    def search(self, query: str, limit: int = 10) -> List[ImageResult]:
        """
        Search LoC collections for images.

        Args:
            query: Search query
            limit: Maximum number of images to return

        Returns:
            List of ImageResult objects
        """
        logger.info(f"Searching Library of Congress for: {query}")

        params = {
            'q': query,
            'fo': 'json',  # JSON format
            'c': min(limit * 3, 100),  # Get extras for filtering
            'at': 'results',
            'fa': [
                'original-format:photo',
                'original-format:print',
                'partof:fsa|habs|haer|yan|fsac|pga|pan|brhc',  # Key photo collections
            ]
        }

        try:
            # Use rate limiter if available (LoC requires 2.0s delay)
            if get_rate_limiter:
                limiter = get_rate_limiter()
                response = limiter.call(
                    'loc',
                    lambda: self.session.get(
                        f"{self.BASE_URL}{self.SEARCH_ENDPOINT}",
                        params=params,
                        timeout=self.timeout
                    )
                )
            else:
                response = self.session.get(
                    f"{self.BASE_URL}{self.SEARCH_ENDPOINT}",
                    params=params,
                    timeout=self.timeout
                )
            response.raise_for_status()

            data = response.json()
            results = data.get('results', [])

            logger.info(f"LoC returned {len(results)} results")

            # Process results
            images = []
            for item in results:
                image_result = self._parse_item(item, query)
                if image_result:
                    images.append(image_result)

                if len(images) >= limit:
                    break

            # Filter by orientation and size
            filtered = self._filter_images(images)

            logger.info(f"Returning {len(filtered)} images after filtering")
            return filtered[:limit]

        except Exception as e:
            logger.error(f"Error searching LoC for '{query}': {e}")
            return []

    def _parse_item(self, item: Dict[str, Any], query: str) -> Optional[ImageResult]:
        """
        Parse a LoC search result item into an ImageResult.

        Args:
            item: JSON item from LoC API
            query: Original search query

        Returns:
            ImageResult or None if not valid
        """
        try:
            # Get image URL
            # LoC uses various URL patterns
            image_url = item.get('image_url')
            if not image_url:
                # Try to construct from ID
                item_id = item.get('id', '')
                if item_id:
                    # Try resources endpoint
                    image_url = f"{self.BASE_URL}{item_id}"
                else:
                    return None

            # Handle URLs that need full resolution
            if image_url:
                # LoC images often have resolution parameters
                # Default sizes: /pnp/, /service/
                download_url = image_url.replace('/service/pnp/', '/pnp/')
                if '?t=r' not in download_url:
                    download_url = f"{download_url}?t=r"  # Request full resolution
            else:
                return None

            # Thumbnail (smaller version)
            thumbnail_url = item.get('thumbnail_image_url', image_url)

            # Title
            title = item.get('title', 'Untitled')
            if isinstance(title, list):
                title = ' '.join(title)

            # Try to get dimensions (not always available)
            # LoC doesn't always provide dimensions upfront
            width = 1920  # Assume reasonable defaults
            height = 1080

            # Attribution
            contributor = item.get('contributor', ['Library of Congress'])
            if isinstance(contributor, list):
                attribution = ', '.join(contributor)
            else:
                attribution = contributor

            return ImageResult(
                download_url=download_url,
                thumbnail_url=thumbnail_url,
                title=title,
                width=width,
                height=height,
                source='loc',
                license='public_domain',
                attribution=attribution,
                search_query=query
            )

        except Exception as e:
            logger.error(f"Error parsing LoC item: {e}")
            return None

    def _filter_images(self, images: List[ImageResult]) -> List[ImageResult]:
        """
        Filter images by criteria.

        Note: LoC doesn't always provide dimensions upfront,
        so we do minimal filtering here.
        """
        # For LoC, we trust the search results more
        # since they're professionally curated
        return images


def test_loc_api():
    """Test the LoC API with sample queries"""
    api = LibraryOfCongressAPI()

    test_queries = [
        "Eisenhower Iran 1953",
        "CIA headquarters Langley",
        "Cold War diplomacy",
        "American embassy Tehran",
        "Jimmy Carter hostage crisis"
    ]

    for query in test_queries:
        print(f"\n{'='*60}")
        print(f"Testing: {query}")
        print('='*60)

        results = api.search(query, limit=5)

        print(f"Found {len(results)} images:")
        for i, img in enumerate(results, 1):
            print(f"\n{i}. {img.title[:80]}")
            print(f"   Attribution: {img.attribution}")
            print(f"   URL: {img.download_url[:80]}...")


if __name__ == '__main__':
    # Run test
    logging.basicConfig(level=logging.INFO)
    test_loc_api()
