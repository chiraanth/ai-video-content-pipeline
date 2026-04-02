"""
Stage 4: Asset Collection

Collects high-quality images for each scene in the script by searching
multiple sources (Wikimedia, Pexels, Unsplash, Pixabay) and downloading
the best matches.

Output:
- assets/ directory with subdirectories per scene
- manifest.json with metadata for all downloaded assets
"""

import os
import sys
import json
import yaml
import re
from pathlib import Path
from typing import List, Dict, Tuple, Set
from dataclasses import asdict


def load_env_file(env_path='.env'):
    """Manually load .env file into environment variables"""
    env_file = Path(env_path)
    if not env_file.exists():
        return

    with open(env_file) as f:
        for line in f:
            line = line.strip()
            # Skip comments and empty lines
            if not line or line.startswith('#'):
                continue
            # Parse KEY=VALUE
            if '=' in line:
                key, value = line.split('=', 1)
                os.environ[key.strip()] = value.strip()


# Load environment variables from .env
load_env_file()

# Add parent to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.image_search import (
    search_cascade,
    download_image,
    get_image_info,
    is_historical_query,
    ImageResult,
    Asset
)
from utils.image_quality import (
    calculate_quality_score,
    passes_minimum_requirements,
    get_quality_summary
)
from utils.video_search import (
    search_pexels_videos,
    download_video
)

# Import entity extraction from stage_topic for query enhancement
try:
    from pipeline.stage_topic import extract_entities, normalize_entity
except ImportError:
    extract_entities = None
    normalize_entity = None


def load_config() -> dict:
    """Load configuration from config.yaml"""
    config_path = Path('config.yaml')
    if not config_path.exists():
        raise FileNotFoundError("config.yaml not found")

    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


def load_script_from_file(project_dir: Path, script_filename: str = 'script.json') -> dict:
    """
    Load script from project directory.

    Args:
        project_dir: Path to project directory
        script_filename: Script filename (default: script.json, use script_full.json for full 33 scenes)

    Returns:
        Script data dict
    """
    script_file = project_dir / script_filename

    if not script_file.exists():
        raise FileNotFoundError(f"{script_filename} not found: {script_file}")

    with open(script_file, 'r') as f:
        return json.load(f)


def load_research_entities(project_dir: Path) -> dict:
    """
    Load pre-curated entities from research.json.

    Extracts:
    - key_figures: Full names of people (e.g., "Mohammad Mosaddegh")
    - timeline: Events and dates
    - turning_points: Pivotal moments

    Args:
        project_dir: Path to project directory

    Returns:
        Dict with 'people', 'events', 'dates' lists
    """
    research_file = project_dir / 'research.json'
    if not research_file.exists():
        return {'people': [], 'events': [], 'dates': []}

    with open(research_file) as f:
        research = json.load(f)

    # Extract people from key_figures
    people = [fig['name'] for fig in research.get('key_figures', [])]

    # Extract timeline entries with dates (for event matching)
    timeline_entries = research.get('timeline', [])
    events = [evt['event'] for evt in timeline_entries]
    dates = [evt['date'] for evt in timeline_entries]

    # Extract turning_points for additional event coverage
    turning_points = research.get('turning_points', [])
    for tp in turning_points:
        if 'moment' in tp:
            events.append(tp['moment'])
        # Extract date if available
        if 'date' in tp:
            dates.append(tp['date'])

    return {
        'people': people,
        'events': events,
        'dates': dates,
        'timeline_entries': timeline_entries,  # For date matching
        'turning_points': turning_points
    }


def enhance_search_queries(scene: dict, research_entities: dict = None) -> dict:
    """
    Extract entities from scene and generate targeted queries for multi-source search.

    Uses HYBRID approach:
    1. Match narration against research.json pre-curated entities (FULL names)
    2. Supplement with spaCy NER runtime extraction
    3. Prioritize research.json entities (more complete names)

    Args:
        scene: Scene dict with narration and visual_description
        research_entities: Pre-curated entities from research.json (optional)

    Returns:
        Dict with:
        - wikipedia_entities: List of entities for Wikipedia article scraping
        - combined_queries: List of enhanced queries for other sources
        - original_queries: Original queries from script (fallback)
        - years: List of years mentioned
    """
    narration = scene.get('narration', '')
    visual_desc = scene.get('visual_description', '')
    original_queries = scene.get('visual_search_queries', [])

    # Combine text for entity extraction
    text = f"{narration} {visual_desc}"
    narration_lower = narration.lower()

    # Extract runtime entities using spaCy if available
    runtime_entities: Set[str] = set()
    if extract_entities:
        runtime_entities = extract_entities(text)

    # Match research.json entities mentioned in scene (HYBRID APPROACH)
    matched_people = []
    if research_entities:
        for person in research_entities.get('people', []):
            # Check if person mentioned in narration (fuzzy match on name parts)
            # Example: "Mohammad Reza Shah Pahlavi" matches if "Shah" or "Pahlavi" in narration
            person_parts = person.lower().split()
            # Match if any significant name part (>3 chars) appears in narration
            significant_parts = [part for part in person_parts if len(part) > 3]
            if any(part in narration_lower for part in significant_parts):
                matched_people.append(person)

    # Combine: prioritize research.json full names, supplement with runtime entities
    all_entities = set(matched_people) | runtime_entities

    # Extract years using regex
    years = list(set(re.findall(r'\b(18|19|20)\d{2}\b', text)))
    years.sort()

    # Match timeline events to this scene (EVENT-BASED QUERIES)
    matched_events = []
    if research_entities and 'timeline_entries' in research_entities:
        for entry in research_entities['timeline_entries']:
            event = entry.get('event', '')
            event_date = entry.get('date', '')

            if not event:
                continue

            # Extract year from event date
            event_year = re.search(r'\b(18|19|20)\d{2}\b', event_date)

            # Match by year (highest confidence)
            if event_year and event_year.group() in years:
                matched_events.append({
                    'event': event,
                    'date': event_date,
                    'score': 10
                })
                continue

            # Match by keywords (event mentioned in narration)
            if event.lower() in narration_lower:
                matched_events.append({
                    'event': event,
                    'date': event_date,
                    'score': 8
                })
                continue

            # Match by word overlap (3+ significant words)
            event_words = set(w for w in event.lower().split() if len(w) > 3)
            narration_words = set(w for w in narration_lower.split() if len(w) > 3)
            overlap = event_words & narration_words
            if len(overlap) >= 3:
                matched_events.append({
                    'event': event,
                    'date': event_date,
                    'score': len(overlap)
                })

    # Sort by score, take top 3
    matched_events.sort(key=lambda x: x['score'], reverse=True)

    # Build enhanced queries
    combined_queries = []

    # PRIORITY 1: Event-specific queries (most targeted)
    for evt in matched_events[:3]:
        combined_queries.append(f"{evt['event']} {evt['date']}")  # Full specificity
        combined_queries.append(evt['event'])  # Event alone
        # Add "historical photograph" for better results on Google CSE/LoC
        if any(year in evt['date'] for year in years if int(year) < 2000):
            combined_queries.append(f"{evt['event']} historical photograph")

    # 1. Entity-based queries (for Wikipedia, LoC, Flickr)
    for entity in all_entities:
        # Entity alone
        combined_queries.append(entity)

        # Entity + year
        if years:
            combined_queries.append(f"{entity} {years[0]}")
            if len(years) > 1:
                combined_queries.append(f"{entity} {years[-1]}")

    # 2. Entity pairs (when multiple entities mentioned)
    entity_list = list(all_entities)
    if len(entity_list) >= 2:
        # First two entities together
        combined_queries.append(f"{entity_list[0]} {entity_list[1]}")

    # 3. Add original queries (often have good context)
    for query in original_queries:
        if query not in combined_queries:
            combined_queries.append(query)

        # Original query + year
        if years and years[0] not in query:
            combined_queries.append(f"{query} {years[0]}")

    # Deduplicate and limit
    seen = set()
    unique_queries = []
    for q in combined_queries:
        q_lower = q.lower().strip()
        if q_lower and q_lower not in seen and len(q) > 2:
            seen.add(q_lower)
            unique_queries.append(q)

    return {
        'wikipedia_entities': list(all_entities),
        'combined_queries': unique_queries[:20],  # Limit to top 20
        'original_queries': original_queries,
        'years': years
    }


def collect_assets_for_scene(
    scene: dict,
    output_dir: Path,
    api_keys: dict,
    target_count: int = 4,
    include_videos: bool = False,
    video_ratio: float = 0.5,
    research_entities: dict = None,
    verbose: bool = True
) -> tuple[List[Asset], List[dict]]:
    """
    Collect and download high-quality images for a single scene using multi-source strategy.

    NEW: Uses HYBRID entity extraction:
    1. Matches narration against research.json pre-curated entities (full names)
    2. Supplements with spaCy NER runtime extraction
    3. Builds targeted queries for Wikipedia articles, LoC, Flickr Commons

    Args:
        scene: Scene dict from script.json (must include visual_search_queries)
        output_dir: Directory to save images (e.g., assets/scene_01/)
        api_keys: Dict with API keys for image sources (pexels, unsplash, flickr, google_cse_key, google_cse_id)
        target_count: Target number of high-quality images per scene
        include_videos: Whether to include video clips
        video_ratio: Ratio of videos to total assets
        research_entities: Pre-curated entities from research.json (optional)
        verbose: Print progress messages

    Returns:
        Tuple of (assets_list, videos_list)
    """
    scene_num = scene.get('scene_number', 0)
    original_queries = scene.get('visual_search_queries', [])

    if not original_queries:
        if verbose:
            print(f"  ⚠️  No visual_search_queries for scene {scene_num}")
        return []

    # Enhance queries with HYBRID entity extraction (research.json + spaCy)
    enhanced = enhance_search_queries(scene, research_entities=research_entities)
    queries = enhanced['combined_queries']
    wikipedia_entities = enhanced['wikipedia_entities']

    if verbose and len(wikipedia_entities) > 0:
        print(f"    Entities: {', '.join(list(wikipedia_entities)[:3])}")

    # Detect if this is historical content (for relaxed quality requirements)
    is_historical = any(is_historical_query(q, scene) for q in queries)

    if verbose:
        era_label = "📜 HISTORICAL" if is_historical else "📱 MODERN"
        print(f"\n  Scene {scene_num} ({era_label}): {original_queries[0][:50]}...")

    # Search cascade with enhanced queries
    search_results = search_cascade(
        queries=queries,
        api_keys=api_keys,
        min_results=target_count * 3,  # Get extras for quality filtering
        rate_limit_delay=0.5,
        scene=scene,
        wikipedia_entities=wikipedia_entities  # NEW: Pass entities for Wikipedia scraping
    )

    if verbose:
        print(f"    Found {len(search_results)} candidates")

    # Metadata validation (if results have metadata)
    validated_results = []
    if search_results and hasattr(search_results[0], 'metadata') and search_results[0].metadata:
        if verbose:
            print(f"    🔍 Validating metadata with Claude...")

        from utils.metadata_validator import validate_image_metadata

        for result in search_results:
            if not hasattr(result, 'metadata') or not result.metadata:
                # No metadata, skip validation (keep it)
                validated_results.append(result)
                continue

            # Validate metadata
            validation = validate_image_metadata(
                image_metadata=result.metadata,
                scene=scene,
                api_key=api_keys.get('anthropic'),
                min_score=7.0
            )

            if validation['passes']:
                result.validation = validation
                validated_results.append(result)
                if verbose:
                    print(f"      ✓ {result.metadata['title'][:40]}: {validation['score']}/10")
            else:
                if verbose:
                    print(f"      ✗ {result.metadata['title'][:40]}: {validation['score']}/10 - {validation['reasoning'][:50]}")

        search_results = validated_results
        if verbose:
            print(f"    📊 After validation: {len(search_results)} passed")
    else:
        if verbose:
            print(f"    ⚠️  No metadata available, skipping validation")

    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)

    # Download validated images
    assets = []
    downloaded_count = 0

    for idx, result in enumerate(search_results):
        # Stop if we have enough final assets
        if len(assets) >= target_count:
            break

        # Determine file extension from URL
        ext = 'jpg'
        if '.png' in result.download_url.lower():
            ext = 'png'
        elif '.jpeg' in result.download_url.lower():
            ext = 'jpg'

        output_path = output_dir / f"img_{downloaded_count + 1:03d}.{ext}"

        # Download
        if download_image(result.download_url, output_path):
            downloaded_count += 1

            # Get image info
            image_info = get_image_info(output_path)

            if image_info['width'] == 0:
                # Failed to read image, delete and skip
                output_path.unlink(missing_ok=True)
                continue

            # Add source info for quality scoring
            image_info['source'] = result.source

            # Calculate quality score
            quality = calculate_quality_score(image_info)

            # Check if it passes minimum requirements (VERY relaxed for Wikimedia historical)
            if not passes_minimum_requirements(image_info, is_historical=is_historical, source=result.source):
                # Delete low-quality image
                output_path.unlink(missing_ok=True)
                if verbose:
                    if is_historical and result.source in ['wikimedia', 'wikipedia', 'loc', 'flickr_commons']:
                        req_label = "300x200"
                    elif is_historical:
                        req_label = "480x360"
                    else:
                        req_label = "1280x720"
                    print(f"    ✗ Rejected: {result.source} - "
                          f"{image_info['width']}x{image_info['height']}, "
                          f"quality={quality:.2f} (min: {req_label})")
                continue

            # Create asset object
            # Handle both 'query' (image_search.ImageResult) and 'search_query' (wikipedia/loc/google_cse ImageResult)
            query_used = getattr(result, 'query', None) or getattr(result, 'search_query', 'unknown')
            source_url = getattr(result, 'url', None) or getattr(result, 'download_url', '')

            asset = Asset(
                file_path=str(output_path),
                source=result.source,
                query=query_used,
                license=result.license,
                attribution=result.attribution,
                source_url=source_url,
                resolution=(image_info['width'], image_info['height']),
                file_size_bytes=image_info['file_size_bytes'],
                quality_score=quality,
                aspect_ratio=image_info['aspect_ratio']
            )

            assets.append(asset)

            if verbose:
                print(f"    ✓ Downloaded: {result.source} - "
                      f"{image_info['width']}x{image_info['height']}, "
                      f"quality={quality:.2f}")

    # Collect videos if enabled
    videos = []
    if include_videos and api_keys.get('pexels'):
        # Calculate how many videos to collect
        num_videos = max(1, int(target_count * video_ratio))
        num_images_adjusted = target_count - num_videos

        if verbose:
            print(f"    Collecting {num_videos} video clips...")

        # Search for videos using same queries
        for query in queries[:2]:  # Use first 2 queries for videos
            if len(videos) >= num_videos:
                break

            video_results = search_pexels_videos(
                query=query,
                api_key=api_keys['pexels'],
                limit=num_videos * 2,
                min_duration=3,
                max_duration=20
            )

            for vid_result in video_results:
                if len(videos) >= num_videos:
                    break

                video_path = output_dir / f"video_{len(videos) + 1:03d}.mp4"

                if download_video(vid_result.download_url, video_path):
                    video_info = {
                        'file': str(video_path),
                        'source': 'pexels_video',
                        'query': vid_result.query,
                        'resolution': f"{vid_result.width}x{vid_result.height}",
                        'duration': vid_result.duration,
                        'download_url': vid_result.download_url,
                        'preview_url': vid_result.preview_url,
                        'file_size_bytes': video_path.stat().st_size if video_path.exists() else 0
                    }
                    videos.append(video_info)

                    if verbose:
                        print(f"    ✓ Video: {vid_result.width}x{vid_result.height}, {vid_result.duration}s")

        # Adjust image count if we got videos
        if videos:
            target_count = num_images_adjusted

    # Sort by quality score (prioritizes resolution and file size)
    assets.sort(key=lambda a: a.quality_score, reverse=True)

    # Keep only target_count best
    assets = assets[:target_count]

    if verbose:
        total_collected = len(assets) + len(videos)
        if total_collected > 0:
            if assets:
                avg_quality = sum(a.quality_score for a in assets) / len(assets)
                print(f"    → Collected {len(assets)} images (avg quality: {avg_quality:.2f})"
                      + (f" + {len(videos)} videos" if videos else ""))
            else:
                print(f"    → Collected {len(videos)} videos only")
        else:
            print(f"    ⚠️  No suitable assets found")

    return assets, videos


def generate_manifest(
    script_data: dict,
    scenes_with_assets: List[Tuple[dict, List[Asset], List[dict]]],
    project_dir: Path
) -> dict:
    """
    Generate manifest.json with metadata for all collected assets.

    Args:
        script_data: The full script dict
        scenes_with_assets: List of (scene_dict, assets_list, videos_list) tuples
        project_dir: Project directory path

    Returns:
        Manifest dict
    """
    import datetime

    # Count assets by source and license
    asset_summary = {}
    license_summary = {}
    total_assets = 0
    total_videos = 0

    for scene, assets, videos in scenes_with_assets:
        for asset in assets:
            total_assets += 1
            asset_summary[asset.source] = asset_summary.get(asset.source, 0) + 1
            license_summary[asset.license] = license_summary.get(asset.license, 0) + 1

        for video in videos:
            total_videos += 1
            asset_summary['pexels_video'] = asset_summary.get('pexels_video', 0) + 1
            license_summary['Pexels Video License'] = license_summary.get('Pexels Video License', 0) + 1

    # Build manifest (script_file will be updated by caller if needed)
    manifest = {
        'generated_at': datetime.datetime.utcnow().isoformat() + 'Z',
        'project': project_dir.name,
        'script_file': 'script.json',  # Default, will be updated
        'total_scenes': len(scenes_with_assets),
        'total_assets': total_assets,
        'total_videos': total_videos,
        'asset_summary': asset_summary,
        'license_summary': license_summary,
        'scenes': []
    }

    # Add scene details
    for scene, assets, videos in scenes_with_assets:
        scene_data = {
            'scene_number': scene.get('scene_number'),
            'script_timestamp': f"{scene.get('timestamp_start')}-{scene.get('timestamp_end')}",
            'narration_preview': scene.get('narration', '')[:80] + '...',
            'asset_count': len(assets),
            'video_count': len(videos),
            'assets': [],
            'videos': []
        }

        for asset in assets:
            asset_data = {
                'file': asset.file_path,
                'type': 'image',
                'source': asset.source,
                'query': asset.query,
                'license': asset.license,
                'attribution': asset.attribution,
                'source_url': asset.source_url,
                'resolution': f"{asset.resolution[0]}x{asset.resolution[1]}",
                'file_size_mb': round(asset.file_size_bytes / (1024 * 1024), 2),
                'quality_score': round(asset.quality_score, 2),
                'aspect_ratio': round(asset.aspect_ratio, 2)
            }

            # Add vision validation metadata if available
            if hasattr(asset, 'vision_score'):
                asset_data['vision_score'] = round(asset.vision_score, 2)
                asset_data['vision_reasoning'] = asset.vision_reasoning
                asset_data['vision_era'] = asset.vision_era
                asset_data['vision_issues'] = asset.vision_issues

            scene_data['assets'].append(asset_data)

        for video in videos:
            video_data = {
                'file': video['file'],
                'type': 'video',
                'source': video['source'],
                'query': video['query'],
                'resolution': video['resolution'],
                'duration': video['duration'],
                'file_size_mb': round(video['file_size_bytes'] / (1024 * 1024), 2) if video['file_size_bytes'] else 0,
                'preview_url': video.get('preview_url', '')
            }
            scene_data['videos'].append(video_data)

        manifest['scenes'].append(scene_data)

    return manifest


def save_manifest(manifest: dict, project_dir: Path) -> Path:
    """
    Save manifest to project directory.

    Args:
        manifest: Manifest dict
        project_dir: Project directory path

    Returns:
        Path to saved manifest.json
    """
    manifest_path = project_dir / 'assets' / 'manifest.json'
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    with open(manifest_path, 'w') as f:
        json.dump(manifest, f, indent=2)

    return manifest_path


def generate_attribution_text(manifest: dict) -> str:
    """
    Generate attribution text for YouTube description.

    Args:
        manifest: Manifest dict

    Returns:
        Attribution text (multi-line)
    """
    lines = ["Image Credits:"]

    # Group by source
    by_source = {}
    for scene in manifest['scenes']:
        for asset in scene['assets']:
            source = asset['source']
            if source not in by_source:
                by_source[source] = []
            if asset['attribution'] and asset['attribution'] not in by_source[source]:
                by_source[source].append(asset['attribution'])

    # Format attribution text
    for source in sorted(by_source.keys()):
        attributions = by_source[source]
        if attributions:
            lines.append(f"\n{source.capitalize()}:")
            for attr in sorted(set(attributions))[:10]:  # Limit to 10 per source
                lines.append(f"  - {attr}")

    return "\n".join(lines)


def run_assets_stage(
    project_name: str = None,
    project_dir: Path = None,
    script_filename: str = 'script.json',
    target_assets_per_scene: int = 4,
    include_videos: bool = False,
    video_ratio: float = 0.5,
    scene_filter: List[int] = None,
    verbose: bool = True
) -> Path:
    """
    Main entry point for Stage 4: Asset Collection.

    Args:
        project_name: Project name (e.g., "iran-us-history")
        project_dir: Or provide direct path to project directory
        script_filename: Script filename (default: script.json, use script_full.json for full 33 scenes)
        target_assets_per_scene: Target number of images per scene
        include_videos: Include video clips
        video_ratio: Ratio of videos to total assets
        scene_filter: List of scene numbers to process (e.g., [1, 5, 10])
        verbose: Print progress messages

    Returns:
        Path to generated manifest.json
    """
    # Determine project directory
    if project_dir is None:
        if project_name is None:
            raise ValueError("Either project_name or project_dir must be provided")
        project_dir = Path('projects') / project_name

    project_dir = Path(project_dir)

    if not project_dir.exists():
        raise FileNotFoundError(f"Project directory not found: {project_dir}")

    if verbose:
        print(f"\n{'='*80}")
        print(f"STAGE 4: ASSET COLLECTION")
        print(f"{'='*80}\n")
        print(f"Project: {project_dir.name}")
        print(f"Script: {script_filename}")

    # Load configuration
    config = load_config()

    # Extract API keys from environment variables
    api_keys = {
        'pexels': os.getenv('PEXELS_API_KEY'),
        'unsplash': os.getenv('UNSPLASH_ACCESS_KEY'),
        'pixabay': os.getenv('PIXABAY_API_KEY'),
        'anthropic': os.getenv('ANTHROPIC_API_KEY'),  # For vision validation
    }

    # Check for Anthropic API key (required for metadata validation)
    if not api_keys.get('anthropic') and verbose:
        print("\n⚠️  ANTHROPIC_API_KEY not configured. Metadata validation disabled.")
        print("   Add to .env file for best results.\n")

    if verbose:
        configured = [k for k, v in api_keys.items() if v]
        if configured:
            print(f"\n✅ API keys configured: {', '.join(configured)}")
        print(f"\n📚 Using metadata-validated sources: Wikipedia, Wikimedia Commons")

    # Load research entities from research.json (for HYBRID entity extraction)
    research_entities = load_research_entities(project_dir)
    if verbose and research_entities['people']:
        print(f"📖 Loaded {len(research_entities['people'])} entities from research.json: "
              f"{', '.join(research_entities['people'][:3])}"
              + (f" + {len(research_entities['people']) - 3} more" if len(research_entities['people']) > 3 else ""))

    # Load script
    script_data = load_script_from_file(project_dir, script_filename)
    scenes = script_data.get('scenes', [])

    if not scenes:
        raise ValueError("No scenes found in script.json")

    # Filter scenes if specified
    if scene_filter:
        scenes = [s for s in scenes if s.get('scene_number') in scene_filter]
        if not scenes:
            raise ValueError(f"No scenes found matching filter: {scene_filter}")
        if verbose:
            print(f"Filtering to scenes: {scene_filter}")

    if verbose:
        print(f"Total scenes: {len(scenes)}")
        print(f"Target assets per scene: {target_assets_per_scene}")
        print(f"\nCollecting assets...")

    # Collect assets for each scene
    scenes_with_assets = []
    total_collected = 0
    total_videos = 0

    if verbose and include_videos:
        print(f"Video collection: ENABLED (ratio: {video_ratio})")

    for scene in scenes:
        scene_num = scene.get('scene_number', 0)
        scene_dir = project_dir / 'assets' / f"scene_{scene_num:02d}"

        assets, videos = collect_assets_for_scene(
            scene=scene,
            output_dir=scene_dir,
            api_keys=api_keys,
            target_count=target_assets_per_scene,
            include_videos=include_videos,
            video_ratio=video_ratio,
            research_entities=research_entities,  # HYBRID entity extraction
            verbose=verbose
        )

        scenes_with_assets.append((scene, assets, videos))
        total_collected += len(assets)
        total_videos += len(videos)

    # Generate manifest
    if verbose:
        print(f"\nGenerating manifest...")

    manifest = generate_manifest(script_data, scenes_with_assets, project_dir)
    # Update manifest with actual script filename used
    manifest['script_file'] = script_filename
    manifest_path = save_manifest(manifest, project_dir)

    # Generate attribution text
    attribution = generate_attribution_text(manifest)
    attribution_path = project_dir / 'assets' / 'ATTRIBUTION.txt'
    with open(attribution_path, 'w') as f:
        f.write(attribution)

    # Print summary
    if verbose:
        print(f"\n{'='*80}")
        print(f"ASSET COLLECTION COMPLETE")
        print(f"{'='*80}\n")
        print(f"Total scenes: {len(scenes)}")
        print(f"Total images collected: {total_collected}")
        if total_videos > 0:
            print(f"Total videos collected: {total_videos}")
            print(f"Average per scene: {total_collected / len(scenes):.1f} images + {total_videos / len(scenes):.1f} videos")
        else:
            print(f"Average per scene: {total_collected / len(scenes):.1f}")
        print(f"\nAssets by source:")
        for source, count in manifest['asset_summary'].items():
            print(f"  {source}: {count}")
        print(f"\nLicenses:")
        for license, count in manifest['license_summary'].items():
            print(f"  {license}: {count}")
        print(f"\nFiles saved:")
        print(f"  Manifest: {manifest_path}")
        print(f"  Attribution: {attribution_path}")
        print(f"  Assets: {project_dir / 'assets'}/")

    return manifest_path


if __name__ == '__main__':
    # Test standalone execution
    import argparse

    parser = argparse.ArgumentParser(description='Stage 4: Asset Collection')
    parser.add_argument('--project', required=True, help='Project name')
    parser.add_argument('--script-file', type=str, default='script.json',
                        help='Script filename (default: script.json, use script_full.json for full 33 scenes)')
    parser.add_argument('--count', type=int, default=4, help='Assets per scene')
    parser.add_argument('--videos', action='store_true', help='Include video clips')
    parser.add_argument('--video-ratio', type=float, default=0.5, help='Ratio of videos to total assets (0.0-1.0)')
    parser.add_argument('--scenes', type=str, help='Comma-separated scene numbers to process (e.g., "1,15,25")')

    args = parser.parse_args()

    # Parse scene filter if provided
    scene_filter = None
    if args.scenes:
        try:
            scene_filter = [int(s.strip()) for s in args.scenes.split(',')]
        except ValueError:
            print(f"Error: Invalid scene numbers: {args.scenes}")
            sys.exit(1)

    try:
        manifest_path = run_assets_stage(
            project_name=args.project,
            script_filename=args.script_file,
            target_assets_per_scene=args.count,
            include_videos=args.videos,
            video_ratio=args.video_ratio,
            scene_filter=scene_filter,
            verbose=True
        )
        print(f"\n✓ Success! Manifest: {manifest_path}")
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
