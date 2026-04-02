"""
Wikipedia Article Image Scraper

Scrapes images directly from Wikipedia articles.
Guarantees relevance because humans already curated the article.
"""

import requests
import logging
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from urllib.parse import quote

logger = logging.getLogger(__name__)


@dataclass
class ImageResult:
    """Result from Wikipedia image search"""
    download_url: str
    thumbnail_url: str
    title: str
    width: int
    height: int
    source: str = "wikipedia"
    license: str = "wikimedia"
    attribution: Optional[str] = None
    search_query: Optional[str] = None


class WikipediaArticleAPI:
    """
    Scrapes images from Wikipedia articles.

    Strategy:
    1. Find Wikipedia article for entity
    2. Extract all image filenames from article
    3. Get high-res URLs from Wikimedia Commons
    4. Return ImageResult objects
    """

    BASE_URL = "https://en.wikipedia.org/w/api.php"
    COMMONS_URL = "https://commons.wikimedia.org/w/api.php"

    def __init__(self, timeout: int = 15, max_retries: int = 3):
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'AI-Video-Pipeline/1.0 (Educational project)'
        })

    def search(self, entity_name: str, limit: int = 10) -> List[ImageResult]:
        """
        Search for images from a Wikipedia article about an entity.

        Args:
            entity_name: Name of person, place, event, or organization
            limit: Maximum number of images to return

        Returns:
            List of ImageResult objects
        """
        logger.info(f"Searching Wikipedia for entity: {entity_name}")

        # Find the article
        article_title = self._find_article(entity_name)
        if not article_title:
            logger.warning(f"No Wikipedia article found for: {entity_name}")
            return []

        logger.info(f"Found article: {article_title}")

        # Extract images from the article
        image_filenames = self._extract_images_from_article(article_title)
        if not image_filenames:
            logger.warning(f"No images found in article: {article_title}")
            return []

        logger.info(f"Found {len(image_filenames)} images in article")

        # Get high-res URLs for each image
        results = []
        for filename in image_filenames[:limit * 2]:  # Get extras for filtering
            image_result = self._get_image_url(filename, entity_name)
            if image_result:
                results.append(image_result)

            if len(results) >= limit:
                break

        # Filter: landscape orientation, minimum size
        filtered = self._filter_images(results, min_width=800, min_height=400)

        logger.info(f"Returning {len(filtered)} images after filtering")
        return filtered[:limit]

    def _find_article(self, entity: str) -> Optional[str]:
        """
        Find Wikipedia article title for an entity.

        Uses opensearch API which handles typos and redirects.
        """
        params = {
            'action': 'opensearch',
            'search': entity,
            'limit': 1,
            'namespace': 0,  # Main namespace only
            'format': 'json'
        }

        try:
            response = self.session.get(
                self.BASE_URL,
                params=params,
                timeout=self.timeout
            )
            response.raise_for_status()

            data = response.json()
            # Format: [query, [titles], [descriptions], [urls]]
            if data and len(data) > 1 and data[1]:
                return data[1][0]

            return None

        except Exception as e:
            logger.error(f"Error finding article for {entity}: {e}")
            return None

    def _extract_images_from_article(self, title: str) -> List[str]:
        """
        Extract all image filenames used in a Wikipedia article.

        Args:
            title: Wikipedia article title

        Returns:
            List of image filenames (e.g., "File:Example.jpg")
        """
        params = {
            'action': 'query',
            'titles': title,
            'prop': 'images',
            'imlimit': 'max',  # Get all images
            'format': 'json'
        }

        try:
            response = self.session.get(
                self.BASE_URL,
                params=params,
                timeout=self.timeout
            )
            response.raise_for_status()

            data = response.json()
            pages = data.get('query', {}).get('pages', {})

            # Get the first (and should be only) page
            page = next(iter(pages.values()))
            images = page.get('images', [])

            # Extract filenames, filter out icons and UI elements
            filenames = []
            for img in images:
                filename = img.get('title', '')
                # Skip common non-content images
                if self._is_content_image(filename):
                    filenames.append(filename)

            return filenames

        except Exception as e:
            logger.error(f"Error extracting images from {title}: {e}")
            return []

    def _is_content_image(self, filename: str) -> bool:
        """Filter out UI icons, flags, symbols"""
        filename_lower = filename.lower()

        # Skip these
        skip_patterns = [
            'icon', 'logo', 'flag', 'symbol', 'badge',
            'stub', 'wikipe', 'commons', 'arrow',
            'button', 'ui-', 'crystal', 'padlock'
        ]

        for pattern in skip_patterns:
            if pattern in filename_lower:
                return False

        # Only keep common image formats
        valid_extensions = ['.jpg', '.jpeg', '.png', '.tif', '.tiff']
        if not any(filename_lower.endswith(ext) for ext in valid_extensions):
            return False

        return True

    def _get_image_url(self, filename: str, entity_name: str) -> Optional[ImageResult]:
        """
        Get high-res download URL for an image from Wikimedia Commons.

        Args:
            filename: Image filename (e.g., "File:Example.jpg")
            entity_name: Original search entity (for search_query field)

        Returns:
            ImageResult or None if error
        """
        params = {
            'action': 'query',
            'titles': filename,
            'prop': 'imageinfo',
            'iiprop': 'url|size|mime|extmetadata',
            'iiurlwidth': 300,  # Thumbnail width
            'format': 'json'
        }

        try:
            # Try Wikipedia first, fallback to Commons
            response = self.session.get(
                self.BASE_URL,
                params=params,
                timeout=self.timeout
            )
            response.raise_for_status()

            data = response.json()
            pages = data.get('query', {}).get('pages', {})
            page = next(iter(pages.values()))

            imageinfo = page.get('imageinfo', [])
            if not imageinfo:
                return None

            info = imageinfo[0]

            # Extract data
            download_url = info.get('url')
            thumbnail_url = info.get('thumburl', download_url)
            width = info.get('width', 0)
            height = info.get('height', 0)

            # Get attribution from metadata
            extmetadata = info.get('extmetadata', {})
            artist = extmetadata.get('Artist', {}).get('value', 'Unknown')
            license_info = extmetadata.get('LicenseShortName', {}).get('value', 'Wikimedia')

            # Extract description for metadata validation
            import re
            description = extmetadata.get('ImageDescription', {}).get('value', '')
            if description:
                description = re.sub(r'<[^>]+>', '', description).strip()

            date = extmetadata.get('DateTimeOriginal', {}).get('value', 'Unknown')

            if not download_url or width == 0:
                return None

            result = ImageResult(
                download_url=download_url,
                thumbnail_url=thumbnail_url,
                title=filename.replace('File:', '').replace('_', ' '),
                width=width,
                height=height,
                source='wikipedia',
                license=license_info,
                attribution=artist,
                search_query=entity_name
            )

            # Add metadata for validation
            result.metadata = {
                'title': result.title,
                'description': description or 'No description available',
                'date': date,
                'source': 'wikipedia'
            }

            return result

        except Exception as e:
            logger.error(f"Error getting URL for {filename}: {e}")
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
            # Minimum size
            if img.width < min_width or img.height < min_height:
                continue

            # Prefer landscape or square (avoid tall portraits)
            aspect_ratio = img.width / img.height if img.height > 0 else 0
            if aspect_ratio < 0.7:  # Too tall
                continue

            filtered.append(img)

        # Sort by size (larger = better quality)
        filtered.sort(key=lambda x: x.width * x.height, reverse=True)

        return filtered


def test_wikipedia_scraper():
    """Test the Wikipedia scraper with sample entities"""
    api = WikipediaArticleAPI()

    test_entities = [
        "Mohammad Mosaddegh",
        "Dwight D. Eisenhower",
        "Winston Churchill",
        "Shah of Iran",
        "Iranian Revolution"
    ]

    for entity in test_entities:
        print(f"\n{'='*60}")
        print(f"Testing: {entity}")
        print('='*60)

        results = api.search(entity, limit=5)

        print(f"Found {len(results)} images:")
        for i, img in enumerate(results, 1):
            print(f"\n{i}. {img.title}")
            print(f"   Size: {img.width}x{img.height}")
            print(f"   License: {img.license}")
            print(f"   URL: {img.download_url[:80]}...")


if __name__ == '__main__':
    # Run test
    logging.basicConfig(level=logging.INFO)
    test_wikipedia_scraper()
