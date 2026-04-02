"""
Stage 3: Script Writing

Takes research and uses AI to write a compelling video script with scene-by-scene breakdown.
Uses a two-pass approach for maximum quality:
  Pass 1: Generate narrative (storytelling focus)
  Pass 2: Break into scenes (timing, visuals, search queries)
"""

import os
import json
from pathlib import Path
from datetime import datetime
import yaml

from utils.ai_client import call_ai


def load_config():
    """Load configuration from config.yaml"""
    config_path = Path(__file__).parent.parent / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def load_script_prompt():
    """Load the script writing system prompt from prompts/script_system.md"""
    prompt_path = Path(__file__).parent.parent / "prompts" / "script_system.md"

    if not prompt_path.exists():
        raise FileNotFoundError(
            f"Script system prompt not found at {prompt_path}\n"
            "Please ensure prompts/script_system.md exists."
        )

    with open(prompt_path, "r") as f:
        return f.read()


def load_scene_breakdown_prompt():
    """Load the scene breakdown system prompt from prompts/scene_breakdown.md"""
    prompt_path = Path(__file__).parent.parent / "prompts" / "scene_breakdown.md"

    if not prompt_path.exists():
        raise FileNotFoundError(
            f"Scene breakdown prompt not found at {prompt_path}\n"
            "Please ensure prompts/scene_breakdown.md exists."
        )

    with open(prompt_path, "r") as f:
        return f.read()


def load_research_from_file(project_dir):
    """
    Load research from research.json in the project directory.

    Args:
        project_dir: Path to the project directory (e.g., projects/iran-us-history/)

    Returns:
        dict: Research data from research.json
    """
    research_file = Path(project_dir) / "research.json"

    if not research_file.exists():
        raise FileNotFoundError(
            f"Research file not found at {research_file}\n"
            "Please run research stage first."
        )

    with open(research_file, "r") as f:
        return json.load(f)


def create_narrative_query(research_data):
    """
    Create the user prompt for Pass 1: Narrative Generation.

    Args:
        research_data: dict with research information

    Returns:
        str: Formatted user prompt
    """
    # Format the research data for the AI
    query = "Transform the following research into a compelling 12-minute video script.\n\n"
    query += "# RESEARCH DATA\n\n"

    # Topic and hook
    query += f"**Topic:** {research_data.get('topic', 'Unknown')}\n\n"
    query += f"**Hook:** {research_data.get('hook', '')}\n\n"

    # Background
    if research_data.get('background'):
        query += f"**Background:**\n{research_data['background']}\n\n"

    # Timeline
    if research_data.get('timeline'):
        query += "**Timeline:**\n"
        for event in research_data['timeline']:
            query += f"- {event.get('date', 'Unknown date')}: {event.get('event', '')}"
            if event.get('dramatic_potential'):
                query += f" [DRAMATIC POTENTIAL: {event['dramatic_potential']}]"
            query += "\n"
        query += "\n"

    # Key figures
    if research_data.get('key_figures'):
        query += "**Key Figures:**\n"
        for figure in research_data['key_figures']:
            query += f"- {figure.get('name', 'Unknown')}: {figure.get('role', '')}\n"
            if figure.get('character_notes'):
                query += f"  Character notes: {figure['character_notes']}\n"
        query += "\n"

    # Turning points
    if research_data.get('turning_points'):
        query += "**Turning Points (use these as dramatic peaks):**\n"
        for tp in research_data['turning_points']:
            query += f"- {tp.get('moment', '')}: {tp.get('what_changed', '')}\n"
        query += "\n"

    # Current state
    if research_data.get('current_state'):
        query += f"**Current State (March 2026):**\n{research_data['current_state']}\n\n"

    # Lesser known facts
    if research_data.get('lesser_known_facts'):
        query += "**Lesser Known Facts (sprinkle these throughout for engagement):**\n"
        for fact in research_data['lesser_known_facts']:
            query += f"- {fact}\n"
        query += "\n"

    query += "---\n\n"
    query += "Now, write a compelling narrative script following the structure and voice guidelines in your system prompt.\n"
    query += "Target: 1,800-2,000 words, conversational tone, present tense for historical events.\n"
    query += "Return your response as a valid JSON object with: title, narrative, key_moments, word_count."

    return query


def generate_narrative(research_data, model=None, verbose=True):
    """
    Pass 1: Generate the narrative script.

    Args:
        research_data: dict with research information
        model: AI model to use (defaults to config setting)
        verbose: Print progress messages

    Returns:
        dict: Narrative script with title, narrative text, key_moments, word_count
    """
    # Load config and prompts
    config = load_config()
    system_prompt = load_script_prompt()

    # Use model from config if not specified
    if model is None:
        model = config.get("models", {}).get("script", "claude-sonnet-4-20250514")

    # Create the narrative query
    user_prompt = create_narrative_query(research_data)

    if verbose:
        print(f"\n📝 Pass 1: Generating narrative script...")
        print(f"   Using model: {model}")
        print(f"   This may take 45-90 seconds...\n")

    # Call AI
    try:
        narrative_result = call_ai(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_format="json"
        )

        if verbose:
            print("✓ Narrative generation complete!")
            print(f"   - Title: {narrative_result.get('title', 'N/A')[:60]}...")
            print(f"   - Word count: {narrative_result.get('word_count', 'N/A')}")
            print(f"   - Key moments: {len(narrative_result.get('key_moments', []))}")

        return narrative_result

    except Exception as e:
        print(f"\n❌ Error during narrative generation: {e}")
        raise


def create_scene_breakdown_query(narrative, research_data, target_duration=12):
    """
    Create the user prompt for Pass 2: Scene Breakdown.

    Args:
        narrative: dict from Pass 1 with narrative text
        research_data: original research data (for reference)
        target_duration: target video duration in minutes

    Returns:
        str: Formatted user prompt
    """
    query = "Break down the following narrative script into scenes for video production.\n\n"
    query += "# NARRATIVE SCRIPT\n\n"
    query += f"**Title:** {narrative.get('title', 'Untitled')}\n\n"
    query += f"**Script:**\n{narrative.get('narrative', '')}\n\n"
    query += "---\n\n"
    query += f"**Target Duration:** {target_duration} minutes (~{target_duration * 150} words at 150 words/min)\n"
    query += f"**Actual Word Count:** {narrative.get('word_count', 'N/A')} words\n\n"

    # Include key moments as timing guidance
    if narrative.get('key_moments'):
        query += "**Key Moments (use as timing guidance):**\n"
        for moment in narrative['key_moments']:
            query += f"- {moment}\n"
        query += "\n"

    query += "---\n\n"
    query += "Break this narrative into 25-35 scenes following the guidelines in your system prompt.\n"
    query += "For each scene provide: timestamp, narration (exact text), visual_description, search_queries, on_screen_text, mood.\n"
    query += "Return your response as a valid JSON object matching the specified structure.\n"

    return query


def generate_scene_breakdown(narrative, research_data, model=None, verbose=True):
    """
    Pass 2: Break narrative into scenes.

    Args:
        narrative: dict from Pass 1
        research_data: original research (for context)
        model: AI model to use
        verbose: Print progress messages

    Returns:
        dict: Complete script with scenes array
    """
    # Load config and prompts
    config = load_config()
    system_prompt = load_scene_breakdown_prompt()

    # Use model from config if not specified
    if model is None:
        model = config.get("models", {}).get("script", "claude-sonnet-4-20250514")

    # Create the scene breakdown query
    user_prompt = create_scene_breakdown_query(narrative, research_data)

    if verbose:
        print(f"\n🎬 Pass 2: Breaking into scenes...")
        print(f"   Using model: {model}")
        print(f"   This may take 45-90 seconds...\n")

    # Call AI
    try:
        scene_result = call_ai(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_format="json"
        )

        if verbose:
            print("✓ Scene breakdown complete!")
            print(f"   - Scenes: {scene_result.get('scene_count', len(scene_result.get('scenes', [])))}")
            print(f"   - Duration: {scene_result.get('total_duration_estimate', 'N/A')}")
            print(f"   - Tags: {len(scene_result.get('tags', []))}")

        return scene_result

    except Exception as e:
        print(f"\n❌ Error during scene breakdown: {e}")
        raise


def validate_script(script_data):
    """
    Validate the script and return quality warnings.

    Args:
        script_data: dict with complete script

    Returns:
        list[str]: List of warning messages (empty if all good)
    """
    warnings = []

    # Check word count
    word_count = script_data.get('total_word_count', 0)
    if word_count < 1500:
        warnings.append(f"⚠️  Word count ({word_count}) is low for a 12-minute video (target: 1800-2000)")
    elif word_count > 2200:
        warnings.append(f"⚠️  Word count ({word_count}) is high for a 12-minute video (target: 1800-2000)")

    # Check scene count
    scene_count = script_data.get('scene_count', len(script_data.get('scenes', [])))
    if scene_count < 20:
        warnings.append(f"⚠️  Scene count ({scene_count}) is low (target: 25-35). Video may feel slow.")
    elif scene_count > 40:
        warnings.append(f"⚠️  Scene count ({scene_count}) is high (target: 25-35). Video may feel rushed.")

    # Check individual scene durations
    scenes = script_data.get('scenes', [])
    for scene in scenes:
        word_count_scene = scene.get('word_count', 0)
        if word_count_scene < 40:  # Less than ~15 seconds
            warnings.append(f"⚠️  Scene {scene.get('scene_number')} is very short ({word_count_scene} words)")
        elif word_count_scene > 250:  # More than ~60 seconds
            warnings.append(f"⚠️  Scene {scene.get('scene_number')} is very long ({word_count_scene} words)")

    # Check for timestamps
    if scenes:
        first_scene = scenes[0]
        if first_scene.get('timestamp_start') != '0:00':
            warnings.append(f"⚠️  First scene should start at 0:00, not {first_scene.get('timestamp_start')}")

    # Check for required fields
    if not script_data.get('title'):
        warnings.append("⚠️  Missing title")
    if not script_data.get('description'):
        warnings.append("⚠️  Missing YouTube description")
    if not script_data.get('tags'):
        warnings.append("⚠️  Missing YouTube tags")

    return warnings


def estimate_scene_durations(scenes):
    """
    Update scene timing estimates based on word count.
    Modifies scenes in place.

    Args:
        scenes: list of scene dicts
    """
    # Speaking rate: ~150 words/minute = 2.5 words/second
    words_per_second = 2.5

    for scene in scenes:
        word_count = scene.get('word_count', 0)
        if word_count:
            duration_seconds = word_count / words_per_second
            scene['estimated_duration_seconds'] = round(duration_seconds, 1)


def check_pacing(scenes):
    """
    Check if pacing maintains interest (something every 30 seconds).

    Args:
        scenes: list of scene dicts

    Returns:
        list[str]: Pacing warnings
    """
    warnings = []

    # This is a simplified check - in reality, the AI prompt handles this
    # But we can flag if any single scene is > 60 seconds
    for scene in scenes:
        duration = scene.get('estimated_duration_seconds', 0)
        if duration > 60:
            warnings.append(
                f"⚠️  Scene {scene.get('scene_number')} is {duration}s long. "
                "Consider breaking into smaller scenes for better pacing."
            )

    return warnings


def save_script(script_data, project_dir, verbose=True):
    """
    Save script results to script.json in the project directory.

    Args:
        script_data: dict with script results
        project_dir: Path to project directory
        verbose: Print progress messages

    Returns:
        Path: Path to saved script file
    """
    project_path = Path(project_dir)
    project_path.mkdir(parents=True, exist_ok=True)

    script_file = project_path / "script.json"

    # Add metadata
    script_data["_metadata"] = {
        "generated_at": datetime.now().isoformat(),
        "stage": "script",
        "version": "1.0",
        "passes": 2  # Two-pass approach
    }

    with open(script_file, "w") as f:
        json.dump(script_data, f, indent=2, ensure_ascii=False)

    if verbose:
        print(f"\n💾 Script saved to: {script_file}")

    return script_file


def run_script_stage(
    project_name=None,
    project_dir=None,
    research_data=None,
    target_duration_minutes=12,
    model=None,
    verbose=True
):
    """
    Run the complete script writing stage (two-pass approach).

    Can be called in three ways:
    1. With project_name: loads research from projects/{project_name}/research.json
    2. With project_dir: loads research from {project_dir}/research.json
    3. With research_data: uses provided research dict directly

    Args:
        project_name: Name of the project (e.g., "iran-us-history")
        project_dir: Full path to project directory
        research_data: Research dict (alternative to loading from file)
        target_duration_minutes: Target video length in minutes (default 12)
        model: AI model to use (defaults to config)
        verbose: Print progress messages

    Returns:
        tuple: (script_data, output_path)
    """
    # Determine project directory
    if project_dir is None:
        if project_name is None:
            raise ValueError("Must provide either project_name or project_dir")
        project_dir = Path(__file__).parent.parent / "projects" / project_name
    else:
        project_dir = Path(project_dir)

    # Load research if not provided
    if research_data is None:
        research_data = load_research_from_file(project_dir)

    if verbose:
        print(f"\n{'='*80}")
        print(f"STAGE 3: SCRIPT WRITING (Two-Pass Approach)")
        print(f"{'='*80}")
        print(f"Topic: {research_data.get('topic', 'Unknown')}")
        print(f"Target: {target_duration_minutes} minutes")

    # Pass 1: Generate narrative
    narrative = generate_narrative(research_data, model=model, verbose=verbose)

    # Pass 2: Break into scenes
    script_data = generate_scene_breakdown(narrative, research_data, model=model, verbose=verbose)

    # Estimate durations
    if script_data.get('scenes'):
        estimate_scene_durations(script_data['scenes'])

    # Validate and check quality
    if verbose:
        print(f"\n🔍 Quality checks...")

    warnings = validate_script(script_data)
    pacing_warnings = check_pacing(script_data.get('scenes', []))
    all_warnings = warnings + pacing_warnings

    if all_warnings:
        print(f"\n⚠️  Quality warnings ({len(all_warnings)}):")
        for warning in all_warnings:
            print(f"   {warning}")
    else:
        print(f"   ✓ All quality checks passed!")

    # Manual review checklist
    if verbose:
        print(f"\n📋 Manual Review Checklist:")
        print(f"   □ Hook is immediately compelling (first 10 words)")
        print(f"   □ Narration sounds natural when read aloud")
        print(f"   □ No jargon without explanation")
        print(f"   □ Visual descriptions are specific and searchable")
        print(f"   □ Current relevance section connects to March 2026")
        print(f"   □ CTA is natural, not forced")

    # Save results
    output_path = save_script(script_data, project_dir, verbose=verbose)

    return script_data, output_path


# CLI interface
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Stage 3: Script Writing")
    parser.add_argument("--project", required=True, help="Project name (e.g., iran-us-history)")
    parser.add_argument("--duration", type=int, default=12, help="Target video duration in minutes (default: 12)")
    parser.add_argument("--model", help="AI model to use (overrides config)")

    args = parser.parse_args()

    try:
        script_data, output_path = run_script_stage(
            project_name=args.project,
            target_duration_minutes=args.duration,
            model=args.model
        )
        print(f"\n✅ Script stage complete!")
        print(f"   Output: {output_path}")
        print(f"\n▶️  Next steps:")
        print(f"   1. Review script: {output_path}")
        print(f"   2. Manually edit if needed")
        print(f"   3. Run localization: python -m pipeline.runner --project {args.project} --run localize --lang all")
        print(f"   4. Or continue: python -m pipeline.runner --project {args.project} --run assets")

    except Exception as e:
        print(f"\n❌ Script stage failed: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
