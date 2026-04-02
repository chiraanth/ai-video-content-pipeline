"""
Stage 3b: Script Localization

Takes English script + research and adapts (not translates) into target languages.
This is the revenue multiplier: one English script → multiple culturally-adapted scripts.

Currently supports:
- Arabic (ar) - High CPM Gulf market
- Spanish (es) - Pan-LatAm reach

Future: Hindi (hi), Urdu (ur)
"""

import os
import json
import re
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import yaml

from utils.ai_client import call_ai


def load_config():
    """Load configuration from config.yaml"""
    config_path = Path(__file__).parent.parent / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def load_localization_prompt(language_code):
    """
    Load the localization system prompt for a specific language.

    Args:
        language_code: Language code (e.g., 'ar', 'es', 'hi', 'ur')

    Returns:
        str: Localization system prompt
    """
    prompt_path = Path(__file__).parent.parent / "prompts" / f"localize_{language_code}.md"

    if not prompt_path.exists():
        raise FileNotFoundError(
            f"Localization prompt not found at {prompt_path}\n"
            f"Please ensure prompts/localize_{language_code}.md exists."
        )

    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read()


def load_script_from_file(project_dir):
    """
    Load English script from script.json in the project directory.

    Args:
        project_dir: Path to the project directory

    Returns:
        dict: English script data
    """
    script_file = Path(project_dir) / "script.json"

    if not script_file.exists():
        raise FileNotFoundError(
            f"English script not found at {script_file}\n"
            "Please run script stage first."
        )

    with open(script_file, "r", encoding="utf-8") as f:
        return json.load(f)


def load_research_from_file(project_dir):
    """
    Load research from research.json in the project directory.

    Args:
        project_dir: Path to the project directory

    Returns:
        dict: Research data
    """
    research_file = Path(project_dir) / "research.json"

    if not research_file.exists():
        raise FileNotFoundError(
            f"Research file not found at {research_file}\n"
            "Please run research stage first."
        )

    with open(research_file, "r", encoding="utf-8") as f:
        return json.load(f)


def create_adaptation_query(english_script, research_data, language_code, language_name):
    """
    Create the user prompt for localization.

    Args:
        english_script: dict with English script data
        research_data: dict with original research
        language_code: Target language code (e.g., 'ar', 'es')
        language_name: Full language name (e.g., 'Arabic', 'Spanish')

    Returns:
        str: Formatted user prompt for the AI
    """
    query = f"""Transform the following English script into {language_name}.

# IMPORTANT: This is ADAPTATION, not translation
You must culturally adapt this script for a {language_name}-speaking audience, not just translate words.

# ORIGINAL RESEARCH DATA
{json.dumps(research_data, indent=2, ensure_ascii=False)}

# ENGLISH SCRIPT
{json.dumps(english_script, indent=2, ensure_ascii=False)}

---

# YOUR TASK

Adapt (not translate) this script for a {language_name} audience following the guidelines in your system prompt.

Key requirements:
1. Reframe the hook to be relevant to {language_name} speakers
2. Add cultural context specific to their region
3. Draw connections to their historical/political experience
4. Use natural {language_name} idioms and phrasing
5. Keep the same scene structure and timing
6. Translate on_screen_text to {language_name}
7. Keep visual_description and visual_search_queries in English

Return a valid JSON object matching the structure specified in your system prompt.
"""

    return query


def adapt_script(english_script, research_data, language_code, model=None, verbose=True):
    """
    Adapt English script to target language.

    Args:
        english_script: dict with English script
        research_data: dict with research
        language_code: Target language code
        model: AI model to use (defaults to config)
        verbose: Print progress messages

    Returns:
        dict: Localized script
    """
    # Load config and language settings
    config = load_config()

    language_config = config.get("languages", {}).get(language_code)
    if not language_config:
        raise ValueError(f"Language '{language_code}' not found in config.yaml")

    language_name = language_config.get("name", language_code.upper())

    # Load localization prompt
    system_prompt = load_localization_prompt(language_code)

    # Use model from config if not specified
    if model is None:
        model = config.get("models", {}).get("localization", "claude-sonnet-4-20250514")

    # Create adaptation query
    user_prompt = create_adaptation_query(
        english_script,
        research_data,
        language_code,
        language_name
    )

    if verbose:
        print(f"\n🌍 Adapting script to {language_name}...")
        print(f"   Using model: {model}")
        print(f"   This may take 60-90 seconds...\n")

    # Call AI
    try:
        localized_script = call_ai(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_format="json"
        )

        # Ensure language metadata is set
        localized_script["language"] = language_code
        localized_script["language_name"] = language_name

        if verbose:
            print(f"✓ {language_name} adaptation complete!")
            print(f"   - Title: {localized_script.get('title', 'N/A')[:60]}...")
            print(f"   - Scenes: {localized_script.get('scene_count', len(localized_script.get('scenes', [])))}")
            print(f"   - Word count: {localized_script.get('total_word_count', 'N/A')}")

        return localized_script

    except Exception as e:
        print(f"\n❌ Error during {language_name} adaptation: {e}")
        raise


def validate_localized_script(script_data, language_code):
    """
    Validate the localized script and return warnings.

    Args:
        script_data: dict with localized script
        language_code: Language code for validation rules

    Returns:
        list[str]: List of warning messages
    """
    warnings = []

    # Check required fields
    if not script_data.get("language"):
        warnings.append("⚠️  Missing 'language' field")
    if not script_data.get("title"):
        warnings.append("⚠️  Missing title")
    if not script_data.get("scenes"):
        warnings.append("⚠️  Missing scenes array")

    scenes = script_data.get("scenes", [])

    # Check scene count
    scene_count = len(scenes)
    if scene_count < 20:
        warnings.append(f"⚠️  Low scene count ({scene_count}). Expected 25-35.")
    elif scene_count > 40:
        warnings.append(f"⚠️  High scene count ({scene_count}). Expected 25-35.")

    # Check that narration is in target language (basic check)
    if scenes:
        sample_narration = scenes[0].get("narration", "")

        # Language-specific character checks
        if language_code == "ar":
            # Check for Arabic script
            if not re.search(r'[\u0600-\u06FF]', sample_narration):
                warnings.append("⚠️  First scene narration doesn't contain Arabic script")

        elif language_code == "es":
            # Check for Spanish characters (not foolproof, but catches English-only)
            # Spanish should have at least some accented characters or Spanish words
            if not re.search(r'[áéíóúñ¿¡]|que|el|la|de|en|por|para', sample_narration, re.IGNORECASE):
                warnings.append("⚠️  First scene narration might not be Spanish (no Spanish markers detected)")

        elif language_code == "hi":
            # Check for Devanagari script
            if not re.search(r'[\u0900-\u097F]', sample_narration):
                warnings.append("⚠️  First scene narration doesn't contain Devanagari script")

        elif language_code == "ur":
            # Check for Urdu script (Arabic-based)
            if not re.search(r'[\u0600-\u06FF]', sample_narration):
                warnings.append("⚠️  First scene narration doesn't contain Urdu script")

    # Check that visual_search_queries are in English
    if scenes:
        for scene in scenes[:3]:  # Check first 3 scenes
            queries = scene.get("visual_search_queries", [])
            if queries:
                # Very basic check - English queries should have English words
                sample_query = queries[0] if queries else ""
                # If it's in Arabic/Hindi/Urdu script, it's wrong
                if re.search(r'[\u0600-\u06FF\u0900-\u097F]', sample_query):
                    warnings.append(f"⚠️  Scene {scene.get('scene_number')}: visual_search_queries should be in English")
                    break

    # Check for on_screen_text translation
    scenes_with_text = [s for s in scenes if s.get("on_screen_text")]
    if scenes_with_text:
        sample_text = scenes_with_text[0].get("on_screen_text", "")

        # Similar language checks as narration
        if language_code == "ar" and not re.search(r'[\u0600-\u06FF]', sample_text):
            warnings.append("⚠️  on_screen_text should be translated to Arabic")
        elif language_code == "es" and not re.search(r'[áéíóúñ¿¡]|[a-zA-Z]', sample_text):
            # Less strict for Spanish since not all text needs accents
            pass

    return warnings


def save_localized_script(script_data, project_dir, language_code, verbose=True):
    """
    Save localized script to script_{lang}.json.

    Args:
        script_data: dict with localized script
        project_dir: Path to project directory
        language_code: Language code
        verbose: Print progress messages

    Returns:
        Path: Path to saved script file
    """
    project_path = Path(project_dir)
    project_path.mkdir(parents=True, exist_ok=True)

    script_file = project_path / f"script_{language_code}.json"

    # Add metadata
    script_data["_metadata"] = {
        "generated_at": datetime.now().isoformat(),
        "stage": "localization",
        "language": language_code,
        "version": "1.0",
        "adapted_from": "script.json"
    }

    with open(script_file, "w", encoding="utf-8") as f:
        json.dump(script_data, f, indent=2, ensure_ascii=False)

    if verbose:
        print(f"\n💾 {language_code.upper()} script saved to: {script_file}")

    return script_file


def run_localization_stage(
    project_name=None,
    project_dir=None,
    languages=None,
    model=None,
    verbose=True
):
    """
    Run the localization stage for one or more languages.

    Can be called in two ways:
    1. With project_name: uses projects/{project_name}/
    2. With project_dir: uses specified directory

    Args:
        project_name: Name of the project (e.g., "iran-us-history")
        project_dir: Full path to project directory
        languages: List of language codes (e.g., ['ar', 'es']) or None for all enabled
        model: AI model to use (defaults to config)
        verbose: Print progress messages

    Returns:
        dict: {language_code: (script_data, output_path)} for each language
    """
    # Determine project directory
    if project_dir is None:
        if project_name is None:
            raise ValueError("Must provide either project_name or project_dir")
        project_dir = Path(__file__).parent.parent / "projects" / project_name
    else:
        project_dir = Path(project_dir)

    # Load English script and research
    english_script = load_script_from_file(project_dir)
    research_data = load_research_from_file(project_dir)

    # Determine which languages to localize
    config = load_config()

    if languages is None:
        # Use all enabled languages except English
        languages = [
            lang for lang, cfg in config.get("languages", {}).items()
            if lang != "en" and cfg.get("enabled", True)
        ]

    if not languages:
        raise ValueError("No languages specified for localization")

    if verbose:
        print(f"\n{'='*80}")
        print(f"STAGE 3B: SCRIPT LOCALIZATION")
        print(f"{'='*80}")
        print(f"English script: {english_script.get('title', 'Unknown')[:60]}...")
        print(f"Target languages: {', '.join([lang.upper() for lang in languages])}")
        print(f"Strategy: Cultural adaptation (not translation)")

    results = {}

    # Run adaptations in parallel
    if len(languages) > 1 and verbose:
        print(f"\n⚡ Running {len(languages)} adaptations in parallel...\n")

    with ThreadPoolExecutor(max_workers=len(languages)) as executor:
        # Submit all adaptation tasks
        future_to_lang = {
            executor.submit(
                adapt_script,
                english_script,
                research_data,
                lang,
                model,
                verbose=False  # Disable per-task verbose to avoid interleaved output
            ): lang
            for lang in languages
        }

        # Collect results as they complete
        for future in as_completed(future_to_lang):
            lang = future_to_lang[future]
            try:
                localized_script = future.result()

                # Validate
                warnings = validate_localized_script(localized_script, lang)

                if verbose:
                    language_name = config.get("languages", {}).get(lang, {}).get("name", lang.upper())
                    print(f"\n✅ {language_name} adaptation complete")
                    print(f"   Title: {localized_script.get('title', 'N/A')[:60]}...")
                    print(f"   Scenes: {localized_script.get('scene_count', len(localized_script.get('scenes', [])))}")

                    if warnings:
                        print(f"   ⚠️  Warnings ({len(warnings)}):")
                        for warning in warnings:
                            print(f"      {warning}")
                    else:
                        print(f"   ✓ All validation checks passed")

                # Save
                output_path = save_localized_script(
                    localized_script,
                    project_dir,
                    lang,
                    verbose=False
                )

                results[lang] = (localized_script, output_path)

            except Exception as e:
                language_name = config.get("languages", {}).get(lang, {}).get("name", lang.upper())
                print(f"\n❌ {language_name} adaptation failed: {e}")
                import traceback
                traceback.print_exc()

    # Manual review checklist
    if verbose and results:
        print(f"\n📋 Manual Review Checklist (check each language):")
        print(f"   □ Hook is culturally reframed (not literal translation)")
        print(f"   □ Local connections present (references to region's perspective)")
        print(f"   □ Tone appropriate for target audience")
        print(f"   □ Idioms are natural (not English idioms translated)")
        print(f"   □ Names/places use local transliterations")
        print(f"   □ Sensitive topics handled appropriately")
        print(f"   □ on_screen_text translated correctly")
        print(f"   □ visual_search_queries remain in English")

    return results


# CLI interface
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Stage 3b: Script Localization")
    parser.add_argument("--project", required=True, help="Project name (e.g., iran-us-history)")
    parser.add_argument(
        "--lang",
        help="Comma-separated language codes (e.g., ar,es) or 'all' for all enabled languages"
    )
    parser.add_argument("--model", help="AI model to use (overrides config)")

    args = parser.parse_args()

    # Parse languages
    if args.lang:
        if args.lang.lower() == "all":
            languages = None  # Will use all enabled from config
        else:
            languages = [lang.strip() for lang in args.lang.split(',')]
    else:
        # Default to ar,es for now
        languages = ['ar', 'es']

    try:
        results = run_localization_stage(
            project_name=args.project,
            languages=languages,
            model=args.model
        )

        print(f"\n{'='*80}")
        print(f"✅ LOCALIZATION COMPLETE")
        print(f"{'='*80}\n")

        for lang, (script_data, output_path) in results.items():
            print(f"   {lang.upper()}: {output_path}")
            print(f"      Title: {script_data.get('title', 'N/A')[:60]}...")
            print(f"      Scenes: {script_data.get('scene_count', 'N/A')}\n")

        print(f"▶️  Next steps:")
        print(f"   1. Review localized scripts manually")
        print(f"   2. Check that narration is culturally adapted (not just translated)")
        print(f"   3. Run audio: python -m pipeline.runner --project {args.project} --run audio --lang all")
        print(f"   4. Or continue: python -m pipeline.runner --project {args.project} --run assets")

    except Exception as e:
        print(f"\n❌ Localization stage failed: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
