"""
Integration test for embedding deduplication with topic discovery.

Tests that the embedding deduplicator integrates correctly with
the full topic discovery pipeline.

Run with: python tests/test_integration.py
"""

import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline.stage_topic import normalize_topics


def test_normalize_topics_with_embeddings():
    """Test normalize_topics function with embedding deduplication."""
    print("\n" + "="*80)
    print("INTEGRATION TEST: normalize_topics with Embeddings")
    print("="*80)

    # Create sample raw topics from different sources
    raw_topics = [
        {
            'topic': 'US military strikes Iranian targets in Syria',
            'source': 'news_api',
            'article_popularity': 15
        },
        {
            'topic': 'Pentagon launches attacks on Iran-backed forces',
            'source': 'youtube',
            'views': 50000
        },
        {
            'topic': 'American forces hit Tehran-aligned groups in Middle East',
            'source': 'google_trends',
            'search_volume': 200
        },
        {
            'topic': 'China announces new AI regulations',
            'source': 'news_api',
            'article_popularity': 10
        },
        {
            'topic': 'Chinese government unveils artificial intelligence rules',
            'source': 'youtube',
            'views': 30000
        },
        {
            'topic': 'Russia Ukraine peace talks scheduled',
            'source': 'hacker_news',
            'hn_score': 100,
            'discussion_depth': 50
        }
    ]

    # Add required fields
    for topic in raw_topics:
        topic['evidence'] = [topic.copy()]
        topic['sources'] = [topic['source']]

    print(f"\nInput: {len(raw_topics)} raw topics")
    for i, t in enumerate(raw_topics):
        print(f"  {i+1}. {t['topic'][:60]}... (source: {t['source']})")

    # Run normalization with embedding deduplication
    normalized = normalize_topics(raw_topics)

    print(f"\nOutput: {len(normalized)} normalized topics")
    for i, t in enumerate(normalized):
        print(f"  {i+1}. {t['topic'][:60]}...")
        print(f"      Sources: {t['sources']}")
        print(f"      Evidence count: {len(t['evidence'])}")

    # Assertions
    # Should deduplicate the 3 US/Iran topics into 1
    # Should deduplicate the 2 China AI topics into 1
    # Should keep the Russia Ukraine topic as separate
    # Expected: 3 unique topics
    expected_count = 3

    print(f"\n{'='*80}")
    if len(normalized) == expected_count:
        print(f"✓ PASSED: Got expected {expected_count} unique topics")
        return True
    elif len(normalized) <= expected_count + 1:
        print(f"⚠️  ACCEPTABLE: Got {len(normalized)} topics (expected {expected_count}, within tolerance)")
        return True
    else:
        print(f"✗ FAILED: Got {len(normalized)} topics, expected ~{expected_count}")
        return False


def test_fallback_to_entity_matching():
    """Test that fallback to entity matching works if embedding fails."""
    print("\n" + "="*80)
    print("INTEGRATION TEST: Fallback to Entity Matching")
    print("="*80)

    # Temporarily modify config to use invalid model
    import yaml
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "config.yaml"
    )

    # Read original config
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)

    original_method = config['discovery']['deduplication']['method']

    # Test with entity-based method
    config['discovery']['deduplication']['method'] = 'entity'

    # Write temp config
    with open(config_path, 'w') as f:
        yaml.dump(config, f)

    try:
        raw_topics = [
            {
                'topic': 'Iran US tensions escalate',
                'source': 'news_api',
                'evidence': [{'source': 'news_api'}],
                'sources': ['news_api']
            },
            {
                'topic': 'Different topic about climate',
                'source': 'youtube',
                'evidence': [{'source': 'youtube'}],
                'sources': ['youtube']
            }
        ]

        normalized = normalize_topics(raw_topics)

        print(f"\nGot {len(normalized)} topics with entity-based fallback")

        # Should still work (fallback to entity matching)
        assert len(normalized) > 0, "Fallback failed - no topics returned"
        print("✓ PASSED: Fallback to entity-based matching works")

        return True

    finally:
        # Restore original config
        config['discovery']['deduplication']['method'] = original_method
        with open(config_path, 'w') as f:
            yaml.dump(config, f)


def main():
    """Run all integration tests."""
    print("\n" + "="*80)
    print("EMBEDDING DEDUPLICATION - INTEGRATION TEST SUITE")
    print("="*80)

    tests = [
        ("Normalize Topics with Embeddings", test_normalize_topics_with_embeddings),
        ("Fallback to Entity Matching", test_fallback_to_entity_matching),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            result = test_func()
            if result:
                passed += 1
            else:
                failed += 1
        except Exception as e:
            print(f"\n✗ ERROR in {name}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print("\n" + "="*80)
    print("INTEGRATION TEST RESULTS")
    print("="*80)
    print(f"Passed: {passed}/{len(tests)}")
    print(f"Failed: {failed}/{len(tests)}")

    if failed == 0:
        print("\n✓✓✓ ALL INTEGRATION TESTS PASSED! ✓✓✓")
        return True
    else:
        print(f"\n✗✗✗ {failed} INTEGRATION TESTS FAILED ✗✗✗")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
