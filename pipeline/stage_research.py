"""
Stage 2: Deep Research

Takes a topic and uses AI to gather comprehensive research for video script writing.
Produces structured research with storytelling potential flagged.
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


def load_research_prompt():
    """Load the research system prompt from prompts/research_system.md"""
    prompt_path = Path(__file__).parent.parent / "prompts" / "research_system.md"

    if not prompt_path.exists():
        raise FileNotFoundError(
            f"Research system prompt not found at {prompt_path}\n"
            "Please ensure prompts/research_system.md exists."
        )

    with open(prompt_path, "r") as f:
        return f.read()


def load_topic_from_file(project_dir):
    """
    Load topic from topic.json in the project directory.

    Args:
        project_dir: Path to the project directory (e.g., projects/iran-us-history/)

    Returns:
        dict: Topic data from topic.json
    """
    topic_file = Path(project_dir) / "topic.json"

    if not topic_file.exists():
        raise FileNotFoundError(
            f"Topic file not found at {topic_file}\n"
            "Please run topic discovery first or create topic.json manually."
        )

    with open(topic_file, "r") as f:
        return json.load(f)


def create_research_query(topic_data):
    """
    Create the user prompt for the research AI call.

    Args:
        topic_data: dict with topic information

    Returns:
        str: Formatted user prompt
    """
    # Extract relevant fields
    topic = topic_data.get("topic", "")
    angle = topic_data.get("angle", "")
    trending_reason = topic_data.get("trending_reason", "")
    suggested_title = topic_data.get("suggested_title", "")

    # Build the query
    query = f"Research the following topic for a documentary-style YouTube video:\n\n"
    query += f"**Topic:** {topic}\n\n"

    if angle:
        query += f"**Angle:** {angle}\n\n"

    if trending_reason:
        query += f"**Why it's trending:** {trending_reason}\n\n"

    if suggested_title:
        query += f"**Suggested video title:** {suggested_title}\n\n"

    query += "Please provide comprehensive research following the structure outlined in your system prompt. "
    query += "Focus on storytelling potential, dramatic moments, and lesser-known facts that will keep viewers engaged.\n\n"
    query += "Remember to return your response as a valid JSON object with all the required sections."

    return query


def research_topic(topic_data, model=None, verbose=True):
    """
    Perform deep research on a topic using AI.

    Args:
        topic_data: dict with topic information (from topic.json)
        model: AI model to use (defaults to config setting)
        verbose: Print progress messages

    Returns:
        dict: Research results in structured format
    """
    # Load config and prompts
    config = load_config()
    system_prompt = load_research_prompt()

    # Use model from config if not specified
    if model is None:
        model = config.get("models", {}).get("research", "claude-sonnet-4-20250514")

    # Create the research query
    user_prompt = create_research_query(topic_data)

    if verbose:
        print(f"\n🔍 Researching topic: {topic_data.get('topic', 'Unknown')}")
        print(f"   Using model: {model}")
        print(f"   This may take 30-60 seconds...\n")

    # Call AI
    try:
        research_result = call_ai(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_format="json"
        )

        if verbose:
            print("✓ Research complete!")
            print(f"   - Timeline events: {len(research_result.get('timeline', []))}")
            print(f"   - Key figures: {len(research_result.get('key_figures', []))}")
            print(f"   - Turning points: {len(research_result.get('turning_points', []))}")
            print(f"   - Lesser known facts: {len(research_result.get('lesser_known_facts', []))}")

        return research_result

    except Exception as e:
        print(f"\n❌ Error during research: {e}")
        raise


def save_research(research_data, project_dir, verbose=True):
    """
    Save research results to research.json in the project directory.

    Args:
        research_data: dict with research results
        project_dir: Path to project directory
        verbose: Print progress messages
    """
    project_path = Path(project_dir)
    project_path.mkdir(parents=True, exist_ok=True)

    research_file = project_path / "research.json"

    # Add metadata
    research_data["_metadata"] = {
        "generated_at": datetime.now().isoformat(),
        "stage": "research",
        "version": "1.0"
    }

    with open(research_file, "w") as f:
        json.dump(research_data, f, indent=2, ensure_ascii=False)

    if verbose:
        print(f"\n💾 Research saved to: {research_file}")

    return research_file


def run_research_stage(project_name=None, project_dir=None, topic_data=None, model=None, verbose=True):
    """
    Run the complete research stage.

    Can be called in three ways:
    1. With project_name: loads topic from projects/{project_name}/topic.json
    2. With project_dir: loads topic from {project_dir}/topic.json
    3. With topic_data: uses provided topic dict directly

    Args:
        project_name: Name of the project (e.g., "iran-us-history")
        project_dir: Full path to project directory
        topic_data: Topic dict (alternative to loading from file)
        model: AI model to use (defaults to config)
        verbose: Print progress messages

    Returns:
        tuple: (research_data, output_path)
    """
    # Determine project directory
    if project_dir is None:
        if project_name is None:
            raise ValueError("Must provide either project_name or project_dir")
        project_dir = Path(__file__).parent.parent / "projects" / project_name
    else:
        project_dir = Path(project_dir)

    # Load topic if not provided
    if topic_data is None:
        topic_data = load_topic_from_file(project_dir)

    # Perform research
    research_data = research_topic(topic_data, model=model, verbose=verbose)

    # Save results
    output_path = save_research(research_data, project_dir, verbose=verbose)

    return research_data, output_path


# CLI interface
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Stage 2: Deep Research")
    parser.add_argument("--project", required=True, help="Project name (e.g., iran-us-history)")
    parser.add_argument("--model", help="AI model to use (overrides config)")

    args = parser.parse_args()

    try:
        research_data, output_path = run_research_stage(
            project_name=args.project,
            model=args.model
        )
        print(f"\n✓ Research stage complete!")
        print(f"  Output: {output_path}")

    except Exception as e:
        print(f"\n❌ Research stage failed: {e}")
        exit(1)
