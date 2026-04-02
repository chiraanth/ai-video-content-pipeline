"""Pipeline Runner - CLI orchestrator for all pipeline stages"""

import os
import sys
import json
import argparse
import re
from pathlib import Path

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline import stage_topic, stage_research, stage_script, stage_localize, stage_assets
import yaml


def sanitize_project_name(topic_name):
    """
    Convert a topic name into a safe directory name.

    Args:
        topic_name: The topic string

    Returns:
        Sanitized directory name (lowercase, hyphens, alphanumeric)
    """
    # Convert to lowercase
    name = topic_name.lower()

    # Replace spaces and special chars with hyphens
    name = re.sub(r'[^a-z0-9]+', '-', name)

    # Remove leading/trailing hyphens
    name = name.strip('-')

    # Limit length
    if len(name) > 50:
        name = name[:50].rstrip('-')

    return name


def run_discover(args):
    """Run topic discovery"""
    result = stage_topic.discover_topics(
        niche=args.niche,
        max_results=args.max_results
    )

    if result:
        stage_topic.display_topics(result)

        print(f"\n💾 Results saved to: topics_candidates.json")
        print(f"\n▶️  To select a topic, run:")
        print(f"   python -m pipeline.runner --select-topic <rank>")
        print(f"\n   Example: python -m pipeline.runner --select-topic 1")
    else:
        print("\n❌ Discovery failed. Check API credentials in .env file.")
        sys.exit(1)


def run_select_topic(args):
    """Select a topic from candidates and create project directory"""

    # Load candidates
    if not os.path.exists('topics_candidates.json'):
        print("❌ No topics_candidates.json found.")
        print("   Run discovery first: python -m pipeline.runner --run discover")
        sys.exit(1)

    with open('topics_candidates.json', 'r') as f:
        candidates = json.load(f)

    if not candidates or not candidates.get('topics'):
        print("❌ No topics found in topics_candidates.json")
        sys.exit(1)

    # Validate rank
    rank = args.select_topic
    if rank < 1 or rank > len(candidates['topics']):
        print(f"❌ Invalid rank: {rank}")
        print(f"   Available ranks: 1-{len(candidates['topics'])}")
        sys.exit(1)

    # Get selected topic
    selected = candidates['topics'][rank - 1]

    print(f"\n{'='*80}")
    print(f"✅ SELECTED TOPIC #{rank}")
    print(f"{'='*80}\n")

    print(f"Topic: {selected['topic']}")
    print(f"Title: {selected['ai_generated_angle']['suggested_title']}")
    print(f"Angle: {selected['ai_generated_angle']['angle']}")
    print(f"Score: {selected['score']:.1f}/100")

    # Create project directory
    project_name = sanitize_project_name(selected['topic'])
    project_dir = os.path.join('projects', project_name)

    if os.path.exists(project_dir):
        response = input(f"\n⚠️  Project directory '{project_name}' already exists. Overwrite? (y/n): ")
        if response.lower() != 'y':
            print("❌ Aborted.")
            sys.exit(0)
    else:
        os.makedirs(project_dir, exist_ok=True)

    # Create topic.json
    topic_data = {
        'topic': selected['topic'],
        'trending_reason': selected['ai_generated_angle']['trending_reason'],
        'angle': selected['ai_generated_angle']['angle'],
        'search_volume': 'high' if selected['score_breakdown']['search_volume'] > 15 else 'medium',
        'competition': 'medium',  # Future: implement competition analysis
        'suggested_title': selected['ai_generated_angle']['suggested_title'],
        'suggested_length_minutes': selected['ai_generated_angle']['estimated_length_minutes'],
        'target_format': 'documentary',
        'discovered_at': candidates['discovered_at'],
        'selected_at': selected['ai_generated_angle'].get('hook_suggestion', ''),
        'hook_suggestion': selected['ai_generated_angle']['hook_suggestion'],
        'visual_filmability': selected['ai_generated_angle']['visual_filmability'],
        'target_audiences': selected['ai_generated_angle']['target_audiences'],
        'score': selected['score'],
        'score_breakdown': selected['score_breakdown'],
        'evidence': selected['evidence']
    }

    topic_file = os.path.join(project_dir, 'topic.json')
    with open(topic_file, 'w') as f:
        json.dump(topic_data, f, indent=2)

    print(f"\n✅ Project created: {project_dir}")
    print(f"   📄 {topic_file}")

    print(f"\n▶️  Next steps:")
    print(f"   1. Review and edit: {topic_file}")
    print(f"   2. Run research stage: python -m pipeline.runner --project {project_name} --run research")
    print(f"   3. Or run full pipeline: python -m pipeline.runner --project {project_name} --run all\n")


def run_stage(args):
    """Run a specific pipeline stage (or all stages)"""

    if args.run == 'discover':
        # Discovery doesn't need a project
        run_discover(args)
        return

    # For other stages, need a project
    if not args.project:
        print("❌ --project is required for this stage")
        print("   Example: python -m pipeline.runner --project iran-us-history --run research")
        sys.exit(1)

    project_dir = os.path.join('projects', args.project)

    if not os.path.exists(project_dir):
        print(f"❌ Project not found: {project_dir}")
        print(f"\n   Available projects:")
        projects_path = Path('projects')
        if projects_path.exists():
            for p in projects_path.iterdir():
                if p.is_dir() and not p.name.startswith('.'):
                    print(f"   - {p.name}")
        sys.exit(1)

    # Check if topic.json exists
    topic_file = os.path.join(project_dir, 'topic.json')
    if not os.path.exists(topic_file):
        print(f"❌ topic.json not found in {project_dir}")
        sys.exit(1)

    print(f"\n{'='*80}")
    print(f"🚀 RUNNING STAGE: {args.run.upper()}")
    print(f"   Project: {args.project}")
    print(f"{'='*80}\n")

    # Route to appropriate stage
    if args.run == 'research':
        # Check if research.json already exists (unless --force)
        research_file = os.path.join(project_dir, 'research.json')
        if os.path.exists(research_file) and not args.force:
            print(f"⚠️  research.json already exists: {research_file}")
            response = input("   Re-run research? This will overwrite existing data. (y/n): ")
            if response.lower() != 'y':
                print("   Skipping research stage.")
                return

        # Run research stage
        try:
            research_data, output_path = stage_research.run_research_stage(
                project_dir=project_dir,
                verbose=True
            )
            print(f"\n{'='*80}")
            print(f"✅ RESEARCH COMPLETE")
            print(f"{'='*80}")
            print(f"\n   Output: {output_path}")
            print(f"\n▶️  Next steps:")
            print(f"   1. Review research: {output_path}")
            print(f"   2. Run script stage: python -m pipeline.runner --project {args.project} --run script")
            print(f"   3. Or continue pipeline: python -m pipeline.runner --project {args.project} --run all\n")
        except Exception as e:
            print(f"\n❌ Research stage failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    elif args.run == 'script':
        # Check if script.json already exists (unless --force)
        script_file = os.path.join(project_dir, 'script.json')
        if os.path.exists(script_file) and not args.force:
            print(f"⚠️  script.json already exists: {script_file}")
            response = input("   Re-run script writing? (y/n): ")
            if response.lower() != 'y':
                print("   Skipping script stage.")
                return

        # Check if research.json exists
        research_file = os.path.join(project_dir, 'research.json')
        if not os.path.exists(research_file):
            print(f"❌ research.json not found: {research_file}")
            print("   Run research stage first.")
            sys.exit(1)

        # Run script stage
        try:
            script_data, output_path = stage_script.run_script_stage(
                project_dir=project_dir,
                verbose=True
            )
            print(f"\n{'='*80}")
            print(f"✅ SCRIPT WRITING COMPLETE")
            print(f"{'='*80}")
            print(f"\n   Output: {output_path}")
            print(f"   Scenes: {script_data.get('scene_count', len(script_data.get('scenes', [])))}")
            print(f"   Duration: {script_data.get('total_duration_estimate', 'N/A')}")
            print(f"\n▶️  Next steps:")
            print(f"   1. Review script: {output_path}")
            print(f"   2. Manually edit narration if needed")
            print(f"   3. Run localization: python -m pipeline.runner --project {args.project} --run localize --lang all")
            print(f"   4. Or continue: python -m pipeline.runner --project {args.project} --run assets\n")
        except Exception as e:
            print(f"\n❌ Script stage failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    elif args.run == 'localize':
        # Determine which languages to localize
        if not args.lang:
            print("❌ --lang parameter required")
            print("   Usage: --lang ar,es  (or --lang all)")
            sys.exit(1)

        # Parse language codes
        if args.lang == 'all':
            with open('config.yaml', 'r') as f:
                config = yaml.safe_load(f)
            languages = [lang for lang, cfg in config['languages'].items()
                        if lang != 'en' and cfg.get('enabled', True)]
        else:
            languages = [lang.strip() for lang in args.lang.split(',')]

        # Validate language codes
        valid_langs = ['hi', 'ur', 'es', 'ar']
        invalid = [lang for lang in languages if lang not in valid_langs]
        if invalid:
            print(f"❌ Invalid language codes: {invalid}")
            print(f"   Valid codes: {valid_langs}")
            sys.exit(1)

        # Check if English script exists
        script_file = os.path.join(project_dir, 'script.json')
        if not os.path.exists(script_file):
            print(f"❌ English script not found: {script_file}")
            print("   Run script stage first.")
            sys.exit(1)

        # Check if research.json exists
        research_file = os.path.join(project_dir, 'research.json')
        if not os.path.exists(research_file):
            print(f"❌ research.json not found: {research_file}")
            print("   Run research stage first.")
            sys.exit(1)

        # Run localization stage
        try:
            results = stage_localize.run_localization_stage(
                project_dir=project_dir,
                languages=languages,
                verbose=True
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
            print(f"   4. Or continue: python -m pipeline.runner --project {args.project} --run assets\n")

        except Exception as e:
            print(f"\n❌ Localization stage failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    elif args.run == 'assets':
        # Check if script.json exists
        script_file = os.path.join(project_dir, 'script.json')
        if not os.path.exists(script_file):
            print(f"❌ English script not found: {script_file}")
            print("   Run script stage first.")
            sys.exit(1)

        # Run asset collection stage
        try:
            manifest_path = stage_assets.run_assets_stage(
                project_dir=project_dir,
                verbose=True
            )

            print(f"\n{'='*80}")
            print(f"✅ ASSET COLLECTION COMPLETE")
            print(f"{'='*80}\n")
            print(f"   Manifest: {manifest_path}")
            print(f"\n▶️  Next steps:")
            print(f"   1. Review assets manually (check quality)")
            print(f"   2. Run audio: python -m pipeline.runner --project {args.project} --run audio --lang all")

        except Exception as e:
            print(f"\n❌ Asset collection failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    elif args.run == 'audio':
        print("❌ Stage 5 (Audio Generation) not yet implemented")
        print("   This is a future enhancement.")
    elif args.run == 'video':
        print("❌ Stage 6 (Video Assembly) not yet implemented")
        print("   This is a future enhancement.")
    elif args.run == 'publish':
        print("❌ Stage 7 (Publishing) not yet implemented")
        print("   This is a future enhancement.")
    elif args.run == 'all':
        print("❌ Full pipeline not yet implemented")
        print("   Currently only Stage 1 (Topic Discovery) is available.")
    else:
        print(f"❌ Unknown stage: {args.run}")
        sys.exit(1)


def main():
    """Main CLI entry point"""

    parser = argparse.ArgumentParser(
        description='AI Video Content Pipeline - Automated multi-language video generation',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Discover trending topics
  python -m pipeline.runner --run discover --niche geopolitics

  # Select a topic from candidates
  python -m pipeline.runner --select-topic 1

  # Run a specific stage
  python -m pipeline.runner --project iran-us-history --run research

  # Run full pipeline
  python -m pipeline.runner --project iran-us-history --run all --lang all
        """
    )

    # Main action
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        '--run',
        choices=['discover', 'research', 'script', 'localize', 'assets', 'audio', 'video', 'publish', 'all'],
        help='Pipeline stage to run'
    )
    group.add_argument(
        '--select-topic',
        type=int,
        metavar='RANK',
        help='Select topic by rank from discovery results (creates project directory)'
    )

    # Project selection
    parser.add_argument(
        '--project',
        type=str,
        help='Project directory name (required for most stages)'
    )

    # Discovery options
    parser.add_argument(
        '--niche',
        type=str,
        default='geopolitics',
        help='Content niche for discovery (default: geopolitics)'
    )
    parser.add_argument(
        '--max-results',
        type=int,
        default=10,
        help='Maximum number of topics to return (default: 10)'
    )

    # Language options
    parser.add_argument(
        '--lang',
        type=str,
        help='Language code(s) for localization: ar,es or "all" (comma-separated, required for localize stage)'
    )

    # Force flag
    parser.add_argument(
        '--force',
        action='store_true',
        help='Force re-run of stage even if output exists'
    )

    args = parser.parse_args()

    # Route to appropriate function
    if args.select_topic:
        run_select_topic(args)
    else:
        run_stage(args)


if __name__ == '__main__':
    main()
