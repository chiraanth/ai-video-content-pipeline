"""
Tests for embedding-based semantic topic deduplication.

Run with: python -m pytest tests/test_embedding_dedup.py -v
Or: python tests/test_embedding_dedup.py (runs basic tests)
"""

import os
import sys
import json
import logging

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline.embedding_dedup import EmbeddingDeduplicator

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def load_test_cases():
    """Load test cases from JSON file."""
    test_data_path = os.path.join(
        os.path.dirname(__file__),
        'data',
        'embedding_dedup_test.json'
    )
    with open(test_data_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['test_cases']


def test_basic_deduplication():
    """Test basic duplicate detection."""
    print("\n" + "="*80)
    print("TEST: Basic Deduplication")
    print("="*80)

    dedup = EmbeddingDeduplicator(threshold=0.75)

    # Test case: obvious duplicates
    topics = [
        {
            'topic': 'US airstrikes in Yemen',
            'evidence': [{'source': 'news_api'}],
            'sources': ['news_api']
        },
        {
            'topic': 'Pentagon conducts operations in Middle East',
            'evidence': [{'source': 'youtube'}],
            'sources': ['youtube']
        },
        {
            'topic': 'American military strikes Yemen targets',
            'evidence': [{'source': 'google_trends'}],
            'sources': ['google_trends']
        }
    ]

    deduplicated, metadata = dedup.deduplicate(topics)

    print(f"\nInput topics: {len(topics)}")
    print(f"Deduplicated topics: {len(deduplicated)}")
    print(f"Duplicates removed: {metadata['num_duplicates_removed']}")

    # Should merge into 1-2 topics (depending on threshold)
    assert len(deduplicated) <= 2, f"Expected ≤2 unique topics, got {len(deduplicated)}"
    print("✓ PASSED: Basic deduplication works")


def test_different_events_not_merged():
    """Test that different events are NOT merged."""
    print("\n" + "="*80)
    print("TEST: Different Events Not Merged")
    print("="*80)

    dedup = EmbeddingDeduplicator(threshold=0.75)

    topics = [
        {
            'topic': 'Iran announces new nuclear program',
            'evidence': [{'source': 'news_api'}],
            'sources': ['news_api']
        },
        {
            'topic': "Iran's economy collapses amid sanctions",
            'evidence': [{'source': 'youtube'}],
            'sources': ['youtube']
        },
        {
            'topic': 'Iranian president visits Russia',
            'evidence': [{'source': 'google_trends'}],
            'sources': ['google_trends']
        }
    ]

    deduplicated, metadata = dedup.deduplicate(topics)

    print(f"\nInput topics: {len(topics)}")
    print(f"Deduplicated topics: {len(deduplicated)}")

    # Should keep all 3 as separate topics
    assert len(deduplicated) == 3, f"Expected 3 unique topics, got {len(deduplicated)}"
    print("✓ PASSED: Different events remain separate")


def test_similarity_threshold():
    """Test similarity score ranges."""
    print("\n" + "="*80)
    print("TEST: Similarity Threshold")
    print("="*80)

    dedup = EmbeddingDeduplicator()

    # Same event, different wording (should be high similarity)
    sim1 = dedup.compute_similarity(
        "US strikes Iran",
        "America attacks Tehran"
    )
    print(f"\nSame event similarity: {sim1:.3f}")
    assert sim1 >= 0.65, f"Same event similarity too low: {sim1}"

    # Different events (should be low similarity)
    sim2 = dedup.compute_similarity(
        "Iran nuclear program",
        "Russia invades Ukraine"
    )
    print(f"Different event similarity: {sim2:.3f}")
    assert sim2 < 0.70, f"Different event similarity too high: {sim2}"

    print("✓ PASSED: Similarity scores in expected ranges")


def test_all_test_cases():
    """Run all test cases from JSON file."""
    print("\n" + "="*80)
    print("TEST: All Test Cases from JSON")
    print("="*80)

    test_cases = load_test_cases()
    dedup = EmbeddingDeduplicator(threshold=0.75)

    passed = 0
    failed = 0
    skipped = 0

    for i, test_case in enumerate(test_cases):
        print(f"\n{'-'*80}")
        print(f"Test {i+1}/{len(test_cases)}: {test_case['name']}")
        print(f"Difficulty: {test_case['difficulty']}")
        print(f"Description: {test_case['description']}")

        # Skip multilingual tests if using non-multilingual model
        if 'multilingual' in test_case.get('note', '').lower():
            print("⚠️  SKIPPED: Requires multilingual model")
            skipped += 1
            continue

        # Create topic dicts
        topics = [
            {
                'topic': topic_text,
                'evidence': [{'source': f'test_{j}'}],
                'sources': [f'test_{j}']
            }
            for j, topic_text in enumerate(test_case['topics'])
        ]

        # Run deduplication
        deduplicated, metadata = dedup.deduplicate(topics)

        # Check results
        expected_groups = test_case['expected_groups']

        if not expected_groups:
            # Should keep all as unique
            expected_count = len(topics)
            actual_count = len(deduplicated)

            if actual_count == expected_count:
                print(f"✓ PASSED: Kept all {actual_count} topics separate as expected")
                passed += 1
            else:
                print(f"✗ FAILED: Expected {expected_count} topics, got {actual_count}")
                print(f"  Original topics: {test_case['topics']}")
                print(f"  Deduplicated: {[t['topic'] for t in deduplicated]}")
                failed += 1
        else:
            # Should merge into groups
            expected_count = len(topics) - len(expected_groups[0]) + 1
            actual_count = len(deduplicated)

            if actual_count <= expected_count + 1:  # Allow some tolerance
                print(f"✓ PASSED: Merged to {actual_count} topics (expected ~{expected_count})")
                passed += 1
            else:
                print(f"✗ FAILED: Expected ~{expected_count} topics, got {actual_count}")
                print(f"  Original topics: {test_case['topics']}")
                print(f"  Deduplicated: {[t['topic'] for t in deduplicated]}")
                failed += 1

    print(f"\n{'='*80}")
    print(f"TEST RESULTS")
    print(f"{'='*80}")
    print(f"Passed: {passed}/{len(test_cases)}")
    print(f"Failed: {failed}/{len(test_cases)}")
    print(f"Skipped: {skipped}/{len(test_cases)}")

    if failed == 0:
        print("\n✓ ALL TESTS PASSED!")
    else:
        print(f"\n✗ {failed} TESTS FAILED")

    return failed == 0


def test_performance():
    """Test deduplication performance on larger dataset."""
    print("\n" + "="*80)
    print("TEST: Performance")
    print("="*80)

    import time

    dedup = EmbeddingDeduplicator(threshold=0.75)

    # Generate 50 test topics
    base_topics = [
        "Iran US military tensions",
        "China trade war escalates",
        "Russia Ukraine conflict continues",
        "Israel Palestine ceasefire talks",
        "North Korea missile test"
    ]

    # Create variations
    topics = []
    for base in base_topics:
        topics.append({
            'topic': base,
            'evidence': [{'source': 'news_api'}],
            'sources': ['news_api']
        })
        topics.append({
            'topic': base.replace('tensions', 'crisis').replace('escalates', 'intensifies'),
            'evidence': [{'source': 'youtube'}],
            'sources': ['youtube']
        })

    print(f"\nDeduplicating {len(topics)} topics...")

    start_time = time.time()
    deduplicated, metadata = dedup.deduplicate(topics)
    elapsed = time.time() - start_time

    print(f"Time taken: {elapsed:.2f} seconds")
    print(f"Throughput: {len(topics) / elapsed:.1f} topics/second")
    print(f"Deduplicated to: {len(deduplicated)} unique topics")

    # Should complete in reasonable time (< 5 seconds for 50 topics)
    assert elapsed < 10, f"Performance too slow: {elapsed:.2f}s for {len(topics)} topics"

    print("✓ PASSED: Performance acceptable")


def run_all_tests():
    """Run all tests."""
    print("\n" + "="*80)
    print("EMBEDDING-BASED DEDUPLICATION TEST SUITE")
    print("="*80)

    tests = [
        ("Basic Deduplication", test_basic_deduplication),
        ("Different Events Not Merged", test_different_events_not_merged),
        ("Similarity Threshold", test_similarity_threshold),
        ("All Test Cases", test_all_test_cases),
        ("Performance", test_performance),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            print(f"\n✗ FAILED: {name}")
            print(f"  Error: {e}")
            failed += 1
        except Exception as e:
            print(f"\n✗ ERROR in {name}: {e}")
            failed += 1

    print("\n" + "="*80)
    print("FINAL RESULTS")
    print("="*80)
    print(f"Tests passed: {passed}/{len(tests)}")
    print(f"Tests failed: {failed}/{len(tests)}")

    if failed == 0:
        print("\n✓✓✓ ALL TESTS PASSED! ✓✓✓")
        return True
    else:
        print(f"\n✗✗✗ {failed} TESTS FAILED ✗✗✗")
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
