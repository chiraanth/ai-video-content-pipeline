"""
Image Quality Assessment

Provides quality scoring and validation for downloaded images.
Ensures only production-quality assets are used in videos.
"""

from typing import Dict


def calculate_quality_score(image_info: dict) -> float:
    """
    Calculate quality score for an image (0.0-1.0).

    Scoring components:
    - Resolution (40%): Higher resolution = better quality
    - Aspect ratio (30%): 16:9 to ultra-wide (1.5-2.4) preferred for video
    - File size (15%): Larger files = less compression = better quality
    - Source credibility (15%): Some sources have better curation

    Args:
        image_info: Dict with keys: width, height, file_size_bytes, source

    Returns:
        Quality score from 0.0 to 1.0
    """
    score = 0.0

    # Resolution component (40%)
    width = image_info.get('width', 0)
    height = image_info.get('height', 0)
    pixels = width * height

    if pixels >= 3840 * 2160:      # 4K
        score += 0.4
    elif pixels >= 2560 * 1440:    # 2K
        score += 0.35
    elif pixels >= 1920 * 1080:    # 1080p (minimum target)
        score += 0.3
    elif pixels >= 1280 * 720:     # 720p (below target)
        score += 0.15
    # else: 0 points for sub-720p

    # Aspect ratio component (30%)
    if height > 0:
        aspect = width / height

        if 1.5 <= aspect <= 2.4:      # 16:9 to cinematic ultra-wide
            score += 0.3
        elif 1.3 <= aspect < 1.5:     # Slightly wide (4:3 to 16:9)
            score += 0.2
        elif aspect > 2.4:            # Too wide (ultra-wide)
            score += 0.1
        # else: 0 points for portrait/square

    # File size component (15%) - proxy for compression quality
    size_mb = image_info.get('file_size_bytes', 0) / (1024 * 1024)

    if size_mb >= 5:        # Large file = minimal compression
        score += 0.15
    elif size_mb >= 2:      # Medium file
        score += 0.1
    elif size_mb >= 1:      # Small file (more compression)
        score += 0.05
    # else: 0 points for tiny files

    # Source credibility (15%)
    source = image_info.get('source', '')

    if source in ['wikimedia', 'wikipedia', 'unsplash']:
        score += 0.15    # Highest curation/quality
    elif source == 'pexels':
        score += 0.12    # Good curation
    elif source == 'pixabay':
        score += 0.08    # Variable quality
    # else: 0 points for unknown sources

    return min(score, 1.0)


def passes_minimum_requirements(image_info: dict, is_historical: bool = False, source: str = None) -> bool:
    """
    Check if image meets minimum production requirements.

    Hard filters (VERY RELAXED for Wikimedia historical photos):
    - Resolution: 1280x720 for modern, 480x360 for historical, 300x200 for Wikimedia historical
    - Orientation: Landscape (aspect ratio >= 1.0)
    - Quality score: At least 0.45 for modern, 0.25 for historical

    Args:
        image_info: Dict with image metadata
        is_historical: If True, use relaxed requirements for vintage content
        source: Image source (e.g., 'wikimedia', 'pexels')

    Returns:
        True if passes all requirements
    """
    # Check resolution (EXTREMELY relaxed for Wikimedia/Wikipedia historical content)
    width = image_info.get('width', 0)
    height = image_info.get('height', 0)
    source = source or image_info.get('source', '')

    # Treat both 'wikimedia' and 'wikipedia' as equivalent for quality checks
    is_wiki_source = source in ['wikimedia', 'wikipedia']

    if is_historical and is_wiki_source:
        # Wikimedia/Wikipedia historical: Accept almost anything (300x200 minimum)
        # These are often scanned archival photos from 1900s-1970s
        # Trust metadata validation to filter out bad ones
        if width < 300 or height < 200:
            return False
    elif is_historical:
        # Other historical sources: Accept 480x360 minimum
        if width < 480 or height < 360:
            return False
    else:
        # Modern: Require 1280x720 (720p)
        if width < 1280 or height < 720:
            return False

    # Check aspect ratio
    if height > 0:
        aspect = width / height

        # Allow portrait for historical Wikipedia/Wikimedia (e.g., formal portraits of political figures)
        if is_historical and is_wiki_source:
            if aspect < 0.7:  # Reject very tall/thin images
                return False
        else:
            if aspect < 1.0:  # Landscape only for modern content
                return False
    else:
        return False

    # Check quality score (VERY relaxed for Wikipedia/Wikimedia historical)
    quality = calculate_quality_score(image_info)

    if is_historical and is_wiki_source:
        min_quality = 0.15  # Very permissive for archival photos
    elif is_historical:
        min_quality = 0.25  # Somewhat permissive for other historical
    else:
        min_quality = 0.45  # Standard for modern content

    if quality < min_quality:
        return False

    return True


def is_likely_watermarked(url: str, filename: str = "") -> bool:
    """
    Detect likely watermarked images via URL/filename heuristics.

    Common watermark indicators:
    - URL contains: watermark, preview, thumb, sample, demo
    - Filename contains: watermark, wm, preview

    Args:
        url: Download URL
        filename: Optional filename

    Returns:
        True if likely watermarked
    """
    url_lower = url.lower()
    filename_lower = filename.lower()

    watermark_terms = [
        'watermark', 'wm', 'preview', 'thumb', 'thumbnail',
        'sample', 'demo', 'comp', 'proof'
    ]

    for term in watermark_terms:
        if term in url_lower or term in filename_lower:
            return True

    return False


def rank_images_by_quality(images: list, max_results: int = None) -> list:
    """
    Sort images by quality score (highest first) and optionally limit results.

    Args:
        images: List of dicts with image info (must include quality_score key)
        max_results: Optional limit on number of results

    Returns:
        Sorted list (best quality first)
    """
    sorted_images = sorted(
        images,
        key=lambda x: x.get('quality_score', 0),
        reverse=True
    )

    if max_results:
        return sorted_images[:max_results]

    return sorted_images


def get_quality_summary(images: list) -> dict:
    """
    Generate quality statistics for a set of images.

    Args:
        images: List of dicts with quality_score key

    Returns:
        Dict with: count, avg_score, min_score, max_score, high_quality_count
    """
    if not images:
        return {
            'count': 0,
            'avg_score': 0,
            'min_score': 0,
            'max_score': 0,
            'high_quality_count': 0
        }

    scores = [img.get('quality_score', 0) for img in images]

    return {
        'count': len(images),
        'avg_score': sum(scores) / len(scores),
        'min_score': min(scores),
        'max_score': max(scores),
        'high_quality_count': sum(1 for s in scores if s >= 0.8)
    }
