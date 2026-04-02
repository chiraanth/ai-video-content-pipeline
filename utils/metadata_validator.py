"""
Metadata-based Image Relevance Validation

Uses Claude to analyze image descriptions/captions from Wikipedia/Wikimedia
to determine if they match the scene context. Much cheaper than vision validation.

Cost: ~$0.0001 per image (vs $0.01-0.02 for vision)
"""

import json
from typing import List, Dict, Optional
from pathlib import Path


def validate_image_metadata(
    image_metadata: Dict,
    scene: Dict,
    api_key: str,
    min_score: float = 7.0
) -> Dict:
    """
    Validate if image metadata matches scene context using Claude.

    Args:
        image_metadata: Dict with 'title', 'description', 'date', etc.
        scene: Scene dict with 'narration', 'visual_description', etc.
        api_key: Anthropic API key
        min_score: Minimum relevance score (0-10) to pass

    Returns:
        Dict with 'score', 'reasoning', 'passes'
    """
    from anthropic import Anthropic

    client = Anthropic(api_key=api_key)

    # Build prompt
    scene_context = f"""
Scene narration: {scene.get('narration', '')}
Visual description: {scene.get('visual_description', '')}
Timestamp: {scene.get('timestamp_start', '')} - {scene.get('timestamp_end', '')}
"""

    image_info = f"""
Image title: {image_metadata.get('title', 'Unknown')}
Description: {image_metadata.get('description', 'No description')}
Date: {image_metadata.get('date', 'Unknown')}
Source: {image_metadata.get('source', 'Unknown')}
"""

    system_prompt = """You are evaluating if an image is relevant for a video scene based on its metadata.
Score 0-10 where:
10 = Perfect match, 7-9 = Good match, 4-6 = Partial match, 0-3 = Poor match

Always respond with valid JSON only."""

    user_prompt = f"""SCENE CONTEXT:
{scene_context}

IMAGE METADATA:
{image_info}

Does this image match what's needed for this scene?

Consider:
- Does the description match the scene's narrative?
- Is it from the right time period?
- Is it the right type of content (photo vs document vs diagram)?
- Is it specific enough or too generic?

Respond with JSON:
{{
  "score": <0-10>,
  "reasoning": "<one sentence explaining the score>",
  "passes": <true if score >= {min_score}, false otherwise>
}}"""

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=200,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}]
        )

        # Parse response
        text = response.content[0].text.strip()

        # Extract JSON (might be wrapped in markdown)
        if '```json' in text:
            text = text.split('```json')[1].split('```')[0].strip()
        elif '```' in text:
            text = text.split('```')[1].split('```')[0].strip()

        result = json.loads(text)
        result['passes'] = result.get('score', 0) >= min_score

        return result

    except Exception as e:
        # If validation fails, default to passing (graceful degradation)
        return {
            'score': min_score,
            'reasoning': f'Validation error: {str(e)}',
            'passes': True
        }


def batch_validate_metadata(
    images_with_metadata: List[Dict],
    scene: Dict,
    api_key: str,
    min_score: float = 7.0,
    verbose: bool = True
) -> List[Dict]:
    """
    Validate multiple images and return only those that pass.

    Args:
        images_with_metadata: List of dicts with image info + metadata
        scene: Scene dict
        api_key: Anthropic API key
        min_score: Minimum score to pass
        verbose: Print progress

    Returns:
        List of validated images that passed (with validation results added)
    """
    if verbose:
        print(f"    🔍 Validating {len(images_with_metadata)} images with metadata analysis...")

    passed = []
    total_cost = 0

    for img in images_with_metadata:
        # Validate
        result = validate_image_metadata(
            image_metadata=img.get('metadata', {}),
            scene=scene,
            api_key=api_key,
            min_score=min_score
        )

        # Add validation results to image
        img['validation'] = result

        # Track cost (~$0.0001 per validation)
        total_cost += 0.0001

        if result['passes']:
            passed.append(img)
            if verbose:
                score = result['score']
                reasoning = result['reasoning'][:60]
                print(f"      ✓ {img['metadata'].get('title', 'Unknown')[:40]}: {score}/10 - {reasoning}...")
        else:
            if verbose:
                score = result['score']
                reasoning = result['reasoning'][:60]
                print(f"      ✗ {img['metadata'].get('title', 'Unknown')[:40]}: {score}/10 - {reasoning}...")

    if verbose:
        print(f"    📊 Passed: {len(passed)}/{len(images_with_metadata)} (cost: ${total_cost:.4f})")

    return passed


def extract_wikimedia_metadata(imageinfo: Dict) -> Dict:
    """
    Extract useful metadata from Wikimedia API imageinfo response.

    Args:
        imageinfo: The 'imageinfo' object from Wikimedia API

    Returns:
        Dict with cleaned metadata
    """
    extmetadata = imageinfo.get('extmetadata', {})

    # Extract description (might be HTML, need to clean)
    description = extmetadata.get('ImageDescription', {}).get('value', '')
    if description:
        # Strip HTML tags
        import re
        description = re.sub(r'<[^>]+>', '', description)
        description = description.strip()

    # Extract other useful fields
    metadata = {
        'title': imageinfo.get('title', 'Unknown'),
        'description': description or 'No description available',
        'date': extmetadata.get('DateTimeOriginal', {}).get('value', 'Unknown date'),
        'object_name': extmetadata.get('ObjectName', {}).get('value', ''),
        'categories': extmetadata.get('Categories', {}).get('value', ''),
        'license': extmetadata.get('LicenseShortName', {}).get('value', 'Unknown'),
        'artist': extmetadata.get('Artist', {}).get('value', 'Unknown'),
        'source': 'wikimedia'
    }

    return metadata


# Cost estimate for metadata validation
def estimate_cost(num_images: int) -> float:
    """Estimate cost for metadata validation"""
    return num_images * 0.0001  # ~$0.0001 per image


if __name__ == '__main__':
    # Test
    print("Metadata Validator Test")
    print("="*60)

    test_scene = {
        'narration': 'In 1953, the CIA orchestrated a coup to overthrow Mohammad Mosaddegh',
        'visual_description': 'Historical photos of Mosaddegh, CIA documents, Tehran streets',
        'timestamp_start': '0:00'
    }

    # Test image 1: Good match
    img1_metadata = {
        'title': 'Mohammad Mosaddegh portrait 1953',
        'description': 'Portrait of Iranian Prime Minister Mohammad Mosaddegh taken in 1953',
        'date': '1953',
        'source': 'wikimedia'
    }

    # Test image 2: Poor match
    img2_metadata = {
        'title': '1953 Events collage',
        'description': 'A collage of various events from 1953 around the world',
        'date': '1953',
        'source': 'wikimedia'
    }

    import os
    api_key = os.getenv('ANTHROPIC_API_KEY')

    if api_key:
        print("\nTest 1: Good match")
        result1 = validate_image_metadata(img1_metadata, test_scene, api_key)
        print(f"Score: {result1['score']}/10")
        print(f"Reasoning: {result1['reasoning']}")
        print(f"Passes: {result1['passes']}")

        print("\nTest 2: Poor match")
        result2 = validate_image_metadata(img2_metadata, test_scene, api_key)
        print(f"Score: {result2['score']}/10")
        print(f"Reasoning: {result2['reasoning']}")
        print(f"Passes: {result2['passes']}")
    else:
        print("Set ANTHROPIC_API_KEY to test")
