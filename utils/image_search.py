"""
Image Search API Integration

Provides unified interface for searching and downloading images from multiple sources:

HISTORICAL CONTENT (prioritized for relevance):
- Wikipedia Articles (human-curated images from specific entity pages)
- Library of Congress (US historical archives)
- Flickr Commons (institutional museums/archives)
- Wikimedia Commons (public domain search)

MODERN CONTENT:
- Pexels (curated stock photos)
- Unsplash (artistic photography)
- Pixabay (backup source)

FALLBACK:
- Google Custom Search Engine (trusted sources, last resort)

All sources are free with proper attribution.
"""

import os
import sys
import time
import requests
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple, Dict
from pathlib import Path
import json
from urllib.parse import urlencode, quote

# Add parent to path for utils imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import new source APIs
try:
    from utils.wikipedia_scraper import WikipediaArticleAPI
except ImportError:
    WikipediaArticleAPI = None

try:
    from utils.loc_api import LibraryOfCongressAPI
except ImportError:
    LibraryOfCongressAPI = None

# Flickr Commons removed - requires Pro account
FlickrCommonsAPI = None

try:
    from utils.google_cse import GoogleCSEAPI
except ImportError:
    GoogleCSEAPI = None

try:
    from utils.rate_limiter import get_rate_limiter
except ImportError:
    get_rate_limiter = None


@dataclass
class ImageResult:
    """Represents a single image search result"""
    url: str                    # Source page URL
    download_url: str           # Direct download link
    source: str                 # 'wikimedia', 'pexels', 'unsplash', 'pixabay'
    license: str                # License type
    attribution: Optional[str]  # Attribution text (if required)
    width: int
    height: int
    query: str                  # Search query that found this
    api_metadata: dict          # Original API response for debugging
    metadata: dict = None       # Metadata for validation (title, description, date)


@dataclass
class Asset:
    """Represents a downloaded and validated asset"""
    file_path: str              # Local path after download
    source: str
    query: str
    license: str
    attribution: Optional[str]
    source_url: str
    resolution: Tuple[int, int]
    file_size_bytes: int
    quality_score: float
    aspect_ratio: float


class ImageSearchAPI:
    """Base class for image search APIs"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'AI-Video-Pipeline/1.0 (Educational/Research)'
        })

    def search(self, query: str, limit: int = 5) -> List[ImageResult]:
        """Search for images. Must be implemented by subclasses."""
        raise NotImplementedError


class WikimediaAPI(ImageSearchAPI):
    """Wikimedia Commons image search"""

    BASE_URL = "https://commons.wikimedia.org/w/api.php"

    def search(self, query: str, limit: int = 5) -> List[ImageResult]:
        """
        Search Wikimedia Commons for images.

        Args:
            query: Search query string
            limit: Maximum number of results

        Returns:
            List of ImageResult objects
        """
        results = []

        try:
            # Search for images using generator
            params = {
                'action': 'query',
                'format': 'json',
                'generator': 'search',
                'gsrsearch': f'filetype:bitmap {query}',
                'gsrlimit': min(limit * 3, 30),  # Request more to filter later
                'gsrnamespace': 6,  # File namespace
                'prop': 'imageinfo',
                'iiprop': 'url|size|extmetadata',
                'iiurlwidth': 3000,  # Request high-res thumbnail
                'iiurlheight': 3000,
            }

            response = self.session.get(self.BASE_URL, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()

            if 'query' not in data or 'pages' not in data['query']:
                return results

            pages = data['query']['pages']

            for page_id, page in pages.items():
                if 'imageinfo' not in page or not page['imageinfo']:
                    continue

                info = page['imageinfo'][0]

                # Extract metadata
                width = info.get('width', 0)
                height = info.get('height', 0)

                if width == 0 or height == 0:
                    continue

                # IMPORTANT: Use thumburl instead of url to avoid 403 errors
                # thumburl is a scaled version that Wikimedia serves reliably
                download_url = info.get('thumburl', info.get('url', ''))

                # Also get the actual thumb dimensions (which may be smaller than original)
                thumb_width = info.get('thumbwidth', width)
                thumb_height = info.get('thumbheight', height)

                # Skip if thumbnail is too small
                if thumb_width < 1200 or thumb_height < 800:
                    continue

                # Get license info from extmetadata
                extmeta = info.get('extmetadata', {})
                license_short = extmeta.get('LicenseShortName', {}).get('value', 'Unknown')
                license_url = extmeta.get('LicenseUrl', {}).get('value', '')

                # Determine if attribution needed
                attribution = None
                if 'Artist' in extmeta and 'CC' in license_short.upper():
                    artist = extmeta['Artist'].get('value', '')
                    # Clean HTML tags if present
                    import re
                    artist = re.sub(r'<[^>]+>', '', artist).strip()
                    if artist:
                        attribution = f"{artist} / Wikimedia Commons / {license_short}"

                # Extract metadata for validation
                description = extmeta.get('ImageDescription', {}).get('value', '')
                if description:
                    import re
                    description = re.sub(r'<[^>]+>', '', description).strip()
                date = extmeta.get('DateTimeOriginal', {}).get('value', 'Unknown')

                # Create result (use thumb dimensions for accuracy)
                result = ImageResult(
                    url=info.get('descriptionurl', ''),
                    download_url=download_url,
                    source='wikimedia',
                    license=license_short,
                    attribution=attribution,
                    width=thumb_width,
                    height=thumb_height,
                    query=query,
                    api_metadata={'page_title': page.get('title', ''), 'license_url': license_url},
                    metadata={
                        'title': page.get('title', 'Unknown'),
                        'description': description or 'No description available',
                        'date': date,
                        'source': 'wikimedia'
                    }
                )

                results.append(result)

                if len(results) >= limit:
                    break

        except Exception as e:
            print(f"Wikimedia search error for '{query}': {e}")

        return results


class PexelsAPI(ImageSearchAPI):
    """Pexels stock photo and video search"""

    BASE_URL = "https://api.pexels.com/v1/search"
    VIDEO_URL = "https://api.pexels.com/videos/search"

    def search(self, query: str, limit: int = 5) -> List[ImageResult]:
        """
        Search Pexels for stock photos.

        Args:
            query: Search query string
            limit: Maximum number of results

        Returns:
            List of ImageResult objects
        """
        if not self.api_key:
            return []

        results = []

        try:
            params = {
                'query': query,
                'per_page': min(limit, 15),
                'orientation': 'landscape',  # Prefer landscape for video
            }

            headers = {'Authorization': self.api_key}

            response = self.session.get(
                self.BASE_URL,
                params=params,
                headers=headers,
                timeout=15
            )
            response.raise_for_status()
            data = response.json()

            for photo in data.get('photos', []):
                # Get original size info
                src = photo.get('src', {})
                width = photo.get('width', 0)
                height = photo.get('height', 0)

                if width == 0 or height == 0:
                    continue

                # Pexels license doesn't require attribution but we track photographer
                photographer = photo.get('photographer', '')
                attribution = f"{photographer} / Pexels" if photographer else "Pexels"

                result = ImageResult(
                    url=photo.get('url', ''),
                    download_url=src.get('original', src.get('large2x', '')),
                    source='pexels',
                    license='Pexels License',
                    attribution=attribution,
                    width=width,
                    height=height,
                    query=query,
                    api_metadata={'id': photo.get('id'), 'avg_color': photo.get('avg_color')}
                )

                results.append(result)

        except Exception as e:
            print(f"Pexels search error for '{query}': {e}")

        return results


class UnsplashAPI(ImageSearchAPI):
    """Unsplash artistic photography search"""

    BASE_URL = "https://api.unsplash.com/search/photos"

    def search(self, query: str, limit: int = 5) -> List[ImageResult]:
        """
        Search Unsplash for photos.

        Args:
            query: Search query string
            limit: Maximum number of results

        Returns:
            List of ImageResult objects
        """
        if not self.api_key:
            return []

        results = []

        try:
            params = {
                'query': query,
                'per_page': min(limit, 15),
                'orientation': 'landscape',
            }

            headers = {'Authorization': f'Client-ID {self.api_key}'}

            response = self.session.get(
                self.BASE_URL,
                params=params,
                headers=headers,
                timeout=15
            )
            response.raise_for_status()
            data = response.json()

            for photo in data.get('results', []):
                width = photo.get('width', 0)
                height = photo.get('height', 0)

                if width == 0 or height == 0:
                    continue

                # Extract photographer info
                user = photo.get('user', {})
                photographer = user.get('name', '')
                attribution = f"{photographer} / Unsplash" if photographer else "Unsplash"

                # Get download URL
                urls = photo.get('urls', {})
                download_url = urls.get('raw', urls.get('full', ''))

                result = ImageResult(
                    url=photo.get('links', {}).get('html', ''),
                    download_url=download_url,
                    source='unsplash',
                    license='Unsplash License',
                    attribution=attribution,
                    width=width,
                    height=height,
                    query=query,
                    api_metadata={'id': photo.get('id'), 'color': photo.get('color')}
                )

                results.append(result)

        except Exception as e:
            print(f"Unsplash search error for '{query}': {e}")

        return results


class PixabayAPI(ImageSearchAPI):
    """Pixabay stock image search (backup source)"""

    BASE_URL = "https://pixabay.com/api/"

    def search(self, query: str, limit: int = 5) -> List[ImageResult]:
        """
        Search Pixabay for images.

        Args:
            query: Search query string
            limit: Maximum number of results

        Returns:
            List of ImageResult objects
        """
        if not self.api_key:
            return []

        results = []

        try:
            params = {
                'key': self.api_key,
                'q': query,
                'image_type': 'photo',
                'orientation': 'horizontal',
                'per_page': min(limit, 20),
            }

            response = self.session.get(self.BASE_URL, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()

            for hit in data.get('hits', []):
                width = hit.get('imageWidth', 0)
                height = hit.get('imageHeight', 0)

                if width == 0 or height == 0:
                    continue

                # Pixabay attribution (photographer)
                user = hit.get('user', '')
                attribution = f"{user} / Pixabay" if user else "Pixabay"

                result = ImageResult(
                    url=hit.get('pageURL', ''),
                    download_url=hit.get('largeImageURL', hit.get('webformatURL', '')),
                    source='pixabay',
                    license='Pixabay License',
                    attribution=attribution,
                    width=width,
                    height=height,
                    query=query,
                    api_metadata={'id': hit.get('id'), 'tags': hit.get('tags')}
                )

                results.append(result)

        except Exception as e:
            print(f"Pixabay search error for '{query}': {e}")

        return results


def is_historical_query(query: str, scene: dict = None) -> bool:
    """
    Detect if a search query is for historical content.

    Args:
        query: Search query string
        scene: Optional scene dict with narration/timestamp

    Returns:
        True if query appears to be historical
    """
    # Check for historical date patterns
    import re

    # Year patterns (1800-1999) including decades like "1950s"
    if re.search(r'\b(18|19)\d{2}s?\b', query):
        return True

    # Historical keywords
    historical_keywords = [
        'vintage', 'historical', 'archival', 'archive', 'historic',
        'old', 'ancient', 'classic', 'retro', 'traditional',
        'revolution', 'war', 'coup', 'crisis', 'colonial',
        'shah', 'mosaddegh', 'eisenhower', 'churchill', 'khomeini',
        'cold war', 'wwii', 'ww2', 'soviet', 'cia', 'embassy'
    ]

    query_lower = query.lower()
    if any(keyword in query_lower for keyword in historical_keywords):
        return True

    # Check scene narration if provided
    if scene:
        narration = scene.get('narration', '').lower()
        # Look for historical dates in narration
        if re.search(r'\b(18|19)\d{2}\b', narration):
            return True

    return False


def search_cascade(
    queries: List[str],
    api_keys: Dict[str, Optional[str]] = None,
    min_results: int = 3,
    rate_limit_delay: float = 0.5,
    scene: dict = None,
    prefer_historical: bool = None,
    wikipedia_entities: List[str] = None
) -> List[ImageResult]:
    """
    Search multiple sources with intelligent prioritization using human-curated sources.

    For HISTORICAL content (NEW STRATEGY):
    1. Wikipedia Article Images (human-curated, entity-specific)
    2. Library of Congress (US historical archives)
    3. Flickr Commons (institutional museums/archives)
    4. Wikimedia Commons (fallback search)
    5. Google CSE (last resort, broad web search)

    For MODERN content:
    1. Unsplash (high quality modern)
    2. Pexels (curated stock)
    3. Google CSE (broad coverage)
    4. Wikimedia Commons (fallback)

    Args:
        queries: List of search queries to try
        api_keys: Dict with keys: pexels, unsplash, pixabay, flickr, google_cse_key, google_cse_id, anthropic
        min_results: Minimum number of results desired
        rate_limit_delay: Delay between API calls (seconds)
        scene: Optional scene dict for context detection
        prefer_historical: Force historical mode (auto-detected if None)
        wikipedia_entities: List of entities for Wikipedia article scraping

    Returns:
        Combined list of ImageResult objects from all queries
    """
    if api_keys is None:
        api_keys = {}

    # Auto-detect if content is historical
    if prefer_historical is None:
        prefer_historical = any(is_historical_query(q, scene) for q in queries)

    # Initialize existing APIs
    wikimedia = WikimediaAPI()
    pexels = PexelsAPI(api_keys.get('pexels'))
    unsplash = UnsplashAPI(api_keys.get('unsplash'))
    pixabay = PixabayAPI(api_keys.get('pixabay'))

    # Initialize new source APIs
    wikipedia_api = WikipediaArticleAPI() if WikipediaArticleAPI else None
    loc_api = LibraryOfCongressAPI() if LibraryOfCongressAPI else None
    flickr_api = FlickrCommonsAPI(api_keys.get('flickr')) if FlickrCommonsAPI else None

    # Google CSE: Validate credentials before using
    google_cse = None
    if GoogleCSEAPI:
        cse = GoogleCSEAPI(
            api_key=api_keys.get('google_cse_key'),
            search_engine_id=api_keys.get('google_cse_id')
        )
        if cse.validate_credentials():
            google_cse = cse
            import logging
            logging.getLogger(__name__).info("✓ Google CSE validated")
        else:
            import logging
            logging.getLogger(__name__).warning("✗ Google CSE invalid, skipping")

    all_results = []
    seen_urls = set()

    def add_results(results: List):
        """Helper to add unique results"""
        added = 0
        for result in results:
            if result.download_url not in seen_urls:
                all_results.append(result)
                seen_urls.add(result.download_url)
                added += 1
        return added

    if prefer_historical:
        # ========== HISTORICAL MODE: Human-curated sources ==========

        # 1. Wikipedia Article Images (HIGHEST PRIORITY - entity-specific, human-curated)
        if wikipedia_api and wikipedia_entities:
            for entity in wikipedia_entities[:5]:  # Top 5 entities
                # Rate limiting handled by rate_limiter utility
                try:
                    wiki_results = wikipedia_api.search(entity, limit=5)
                    added = add_results(wiki_results)
                    if added > 0:
                        print(f"      [Wikipedia] +{added} from article '{entity}'")
                except Exception as e:
                    print(f"      [Wikipedia] Error for {entity}: {e}")

                if len(all_results) >= min_results:
                    break

        # 2. Library of Congress (US historical content)
        if len(all_results) < min_results and loc_api:
            # Detect US-related scenes for increased query coverage
            is_us_related = any(
                kw in ' '.join(queries[:5]).lower()
                for kw in ['eisenhower', 'roosevelt', 'cia', 'president', 'american',
                           'us ', 'u.s.', 'washington', 'embassy', 'carter', 'reagan',
                           'kennedy', 'nixon', 'ford', 'truman', 'state department',
                           'pentagon', 'white house', 'congress']
            )

            max_loc_queries = 6 if is_us_related else 3

            for query in queries[:max_loc_queries]:
                # Rate limiting (2.0s delay) handled by rate_limiter utility
                try:
                    loc_results = loc_api.search(query, limit=3)
                    added = add_results(loc_results)
                    if added > 0:
                        print(f"      [LoC] +{added} for '{query[:40]}'")
                except Exception as e:
                    print(f"      [LoC] Error: {e}")

                if len(all_results) >= min_results:
                    break

        # 3. Flickr Commons (institutional archives)
        if len(all_results) < min_results and flickr_api:
            for query in queries[:5]:
                # Rate limiting handled by rate_limiter utility
                try:
                    flickr_results = flickr_api.search(query, limit=3)
                    added = add_results(flickr_results)
                    if added > 0:
                        print(f"      [Flickr Commons] +{added} for '{query[:40]}'")
                except Exception as e:
                    print(f"      [Flickr] Error: {e}")

                if len(all_results) >= min_results:
                    break

        # 4. Wikimedia Commons (fallback search)
        if len(all_results) < min_results:
            for query in queries[:10]:
                # Rate limiting handled by rate_limiter utility
                wikimedia_results = wikimedia.search(query, limit=5)
                added = add_results(wikimedia_results)
                if added > 0:
                    print(f"      [Wikimedia] +{added} for '{query[:40]}'")

                if len(all_results) >= min_results:
                    break

        # 5. Google CSE (last resort for historical)
        if len(all_results) < min_results and google_cse:
            for query in queries[:3]:  # Limit queries to control cost
                # Rate limiting handled by rate_limiter utility
                try:
                    cse_results = google_cse.search(query, limit=10)
                    added = add_results(cse_results)
                    if added > 0:
                        print(f"      [Google CSE] +{added} for '{query[:40]}'")
                except Exception as e:
                    print(f"      [Google CSE] Error: {e}")

                if len(all_results) >= min_results:
                    break

    else:
        # ========== MODERN MODE: Metadata-based sources only ==========
        # Stock photos (Pexels, Unsplash, Pixabay) disabled - no metadata for validation

        # 1. Wikimedia Commons (primary source with metadata)
        for query in queries[:10]:
            # Rate limiting handled by rate_limiter utility
            wikimedia_results = wikimedia.search(query, limit=5)
            added = add_results(wikimedia_results)
            if added > 0:
                print(f"      [Wikimedia] +{added} for '{query[:40]}'")

            if len(all_results) >= min_results:
                break

        # 2. Google CSE (fallback - has metadata but currently disabled due to 403 error)
        if len(all_results) < min_results and google_cse:
            for query in queries[:3]:
                # Rate limiting handled by rate_limiter utility
                try:
                    cse_results = google_cse.search(query, limit=10)
                    added = add_results(cse_results)
                    if added > 0:
                        print(f"      [Google CSE] +{added} for '{query[:40]}'")
                except Exception as e:
                    print(f"      [Google CSE] Error: {e}")

                if len(all_results) >= min_results:
                    break

    # ========== ABSTRACT SCENE FALLBACK ==========
    # For abstract/ceremonial scenes with no specific photos, fallback to period-appropriate imagery
    if len(all_results) < min_results and prefer_historical:
        abstract_keywords = ['ceremony', 'gift', 'symbolic', 'friendship', 'diplomatic',
                             'gesture', 'meeting', 'summit', 'relations', 'alliance']
        is_abstract = any(kw in ' '.join(queries[:3]).lower() for kw in abstract_keywords)

        if is_abstract and wikimedia:
            # Extract year for period-appropriate fallback
            import re
            years = []
            for q in queries[:5]:
                year_match = re.findall(r'\b(18|19|20)\d{2}\b', q)
                years.extend(year_match)

            year = years[0] if years else '1950s'

            fallback_queries = [
                f"diplomatic ceremony {year}",
                f"state visit {year}",
                f"official ceremony {year}",
                f"international relations {year}"
            ]

            for query in fallback_queries:
                # Rate limiting handled by rate_limiter utility
                results = wikimedia.search(query, limit=3)
                added = add_results(results)
                if added > 0:
                    print(f"      [Wikimedia Fallback] +{added} for '{query}'")

                if len(all_results) >= min_results:
                    break

    return all_results


def download_image(url: str, output_path: Path, max_retries: int = 3) -> bool:
    """
    Download an image from URL to local path.

    Args:
        url: Image download URL
        output_path: Local file path to save to
        max_retries: Maximum number of retry attempts

    Returns:
        True if successful, False otherwise
    """
    for attempt in range(max_retries):
        try:
            # Use better headers to avoid 403 errors
            headers = {
                'User-Agent': 'AI-Video-Pipeline/1.0 (Educational; Research)',
                'Accept': 'image/jpeg,image/png,image/webp,image/*;q=0.8',
            }

            response = requests.get(url, headers=headers, timeout=30, stream=True)
            response.raise_for_status()

            # Ensure parent directory exists
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Download in chunks
            with open(output_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)

            return True

        except Exception as e:
            if attempt < max_retries - 1:
                time.sleep(1 * (attempt + 1))  # Exponential backoff
                continue
            else:
                # Only print error on final failure (to reduce noise)
                # print(f"Failed to download {url}: {e}")
                return False

    return False


def get_image_info(file_path: Path) -> dict:
    """
    Extract image metadata (resolution, file size, aspect ratio).

    Args:
        file_path: Path to image file

    Returns:
        Dict with: width, height, file_size_bytes, aspect_ratio
    """
    try:
        from PIL import Image

        with Image.open(file_path) as img:
            width, height = img.size

        file_size = file_path.stat().st_size
        aspect_ratio = width / height if height > 0 else 0

        return {
            'width': width,
            'height': height,
            'file_size_bytes': file_size,
            'aspect_ratio': aspect_ratio
        }

    except Exception as e:
        print(f"Error reading image info for {file_path}: {e}")
        return {
            'width': 0,
            'height': 0,
            'file_size_bytes': 0,
            'aspect_ratio': 0
        }


def passes_minimum_requirements(result: ImageResult) -> bool:
    """
    Check if an image meets minimum quality requirements.

    Hard filters:
    - Resolution >= 1920x1080 (1080p minimum)
    - Landscape orientation (aspect ratio >= 1.0)
    - Not obviously watermarked (basic heuristics)

    Args:
        result: ImageResult to check

    Returns:
        True if passes all requirements
    """
    # Check resolution
    if result.width < 1920 or result.height < 1080:
        return False

    # Check aspect ratio (must be landscape or square)
    aspect_ratio = result.width / result.height if result.height > 0 else 0
    if aspect_ratio < 1.0:
        return False

    # Basic watermark detection (filename/URL heuristics)
    url_lower = result.download_url.lower()
    if any(term in url_lower for term in ['watermark', 'preview', 'thumb', 'sample']):
        return False

    return True
