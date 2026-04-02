"""
Video Search API Integration

Provides video clip search from Pexels (free API).
Videos are perfect for adding dynamic movement to historical documentaries.
"""

import os
import time
import requests
from dataclasses import dataclass
from typing import List, Optional
from pathlib import Path


@dataclass
class VideoResult:
    """Represents a single video search result"""
    url: str                    # Source page URL
    download_url: str           # Direct download link (MP4)
    source: str                 # 'pexels_video'
    width: int
    height: int
    duration: int               # Duration in seconds
    query: str                  # Search query that found this
    preview_url: str            # Preview image
    video_files: list           # Available quality options


def search_pexels_videos(query: str, api_key: str, limit: int = 3, min_duration: int = 3, max_duration: int = 30) -> List[VideoResult]:
    """
    Search Pexels for stock video clips.
    
    Args:
        query: Search query string
        api_key: Pexels API key
        limit: Maximum number of results
        min_duration: Minimum clip duration in seconds
        max_duration: Maximum clip duration in seconds
    
    Returns:
        List of VideoResult objects
    """
    if not api_key:
        return []
    
    results = []
    
    try:
        params = {
            'query': query,
            'per_page': min(limit * 2, 15),  # Request extra to filter
            'orientation': 'landscape',
        }
        
        headers = {'Authorization': api_key}
        
        response = requests.get(
            'https://api.pexels.com/videos/search',
            params=params,
            headers=headers,
            timeout=15
        )
        response.raise_for_status()
        data = response.json()
        
        for video in data.get('videos', []):
            duration = video.get('duration', 0)
            
            # Filter by duration
            if duration < min_duration or duration > max_duration:
                continue
            
            # Get video files (different quality options)
            video_files = video.get('video_files', [])
            if not video_files:
                continue
            
            # Find HD quality (1920x1080 or best available)
            hd_file = None
            for vf in video_files:
                if vf.get('width', 0) >= 1920:
                    hd_file = vf
                    break
            
            if not hd_file:
                # Use highest quality available
                hd_file = max(video_files, key=lambda x: x.get('width', 0) * x.get('height', 0))
            
            result = VideoResult(
                url=video.get('url', ''),
                download_url=hd_file.get('link', ''),
                source='pexels_video',
                width=hd_file.get('width', 0),
                height=hd_file.get('height', 0),
                duration=duration,
                query=query,
                preview_url=video.get('image', ''),
                video_files=video_files
            )
            
            results.append(result)
            
            if len(results) >= limit:
                break
        
    except Exception as e:
        print(f"Pexels video search error for '{query}': {e}")
    
    return results


def download_video(url: str, output_path: Path, max_retries: int = 3) -> bool:
    """
    Download a video from URL to local path.
    
    Args:
        url: Video download URL
        output_path: Local file path to save to
        max_retries: Maximum number of retry attempts
    
    Returns:
        True if successful, False otherwise
    """
    for attempt in range(max_retries):
        try:
            # Use better headers
            headers = {
                'User-Agent': 'AI-Video-Pipeline/1.0 (Educational; Research)',
                'Accept': 'video/mp4,video/*;q=0.8',
            }
            
            response = requests.get(url, headers=headers, timeout=60, stream=True)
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
                time.sleep(2 * (attempt + 1))  # Longer delay for videos
                continue
            else:
                return False
    
    return False
