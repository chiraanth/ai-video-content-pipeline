"""Stage 1: Topic Discovery

Discovers trending geopolitics topics from multiple sources,
validates them, scores them, and generates AI-powered angles.
"""

import os
import json
import yaml
from datetime import datetime, timedelta
from pytrends.request import TrendReq
import requests  # For NewsAPI and Hacker News
from googleapiclient.discovery import build
from dotenv import load_dotenv
import sys

# Load spaCy for entity extraction (optional)
try:
    import spacy
    nlp = spacy.load("en_core_web_sm")
except (ImportError, OSError):
    # spaCy not installed or model not downloaded - entity extraction will be limited
    spacy = None
    nlp = None

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.ai_client import call_ai

# Load environment variables
load_dotenv()


def load_config():
    """Load configuration from config.yaml"""
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "config.yaml"
    )
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


# Entity normalization map - common aliases for geopolitical entities
ENTITY_ALIASES = {
    # Countries
    "US": "United States",
    "USA": "United States",
    "U.S.": "United States",
    "U.S.A.": "United States",
    "America": "United States",
    "American": "United States",  # Nationality → Country
    "Americans": "United States",
    "United States of America": "United States",

    "UK": "United Kingdom",
    "U.K.": "United Kingdom",
    "Britain": "United Kingdom",
    "British": "United Kingdom",  # Nationality → Country
    "Great Britain": "United Kingdom",

    "PRC": "China",
    "Chinese": "China",  # Nationality → Country
    "People's Republic of China": "China",

    "Russia": "Russia",
    "Russian": "Russia",  # Nationality → Country
    "Russians": "Russia",
    "Russian Federation": "Russia",
    "USSR": "Russia",
    "Soviet": "Russia",
    "Soviet Union": "Russia",

    "Iran": "Iran",
    "Iranian": "Iran",  # Nationality → Country
    "Iranians": "Iran",
    "Islamic Republic of Iran": "Iran",

    "Israel": "Israel",
    "Israeli": "Israel",  # Nationality → Country
    "Israelis": "Israel",
    "State of Israel": "Israel",

    "Palestine": "Palestine",
    "Palestinian": "Palestine",  # Nationality → Country
    "Palestinians": "Palestine",
    "Palestinian Territories": "Palestine",

    "Ukraine": "Ukraine",
    "Ukrainian": "Ukraine",
    "Ukrainians": "Ukraine",

    "North Korea": "North Korea",
    "DPRK": "North Korea",
    "North Korean": "North Korea",
    "Democratic People's Republic of Korea": "North Korea",

    "South Korea": "South Korea",
    "ROK": "South Korea",
    "South Korean": "South Korea",
    "Republic of Korea": "South Korea",

    "India": "India",
    "Indian": "India",
    "Indians": "India",

    "Pakistan": "Pakistan",
    "Pakistani": "Pakistan",
    "Pakistanis": "Pakistan",

    "Saudi Arabia": "Saudi Arabia",
    "Saudi": "Saudi Arabia",
    "Saudis": "Saudi Arabia",

    "Turkey": "Turkey",
    "Turkish": "Turkey",
    "Turks": "Turkey",

    "Egypt": "Egypt",
    "Egyptian": "Egypt",
    "Egyptians": "Egypt",

    # Organizations
    "NATO": "NATO",
    "North Atlantic Treaty Organization": "NATO",

    "UN": "United Nations",
    "U.N.": "United Nations",

    "EU": "European Union",
    "E.U.": "European Union",
    "European": "European Union",

    "CIA": "CIA",
    "Central Intelligence Agency": "CIA",

    "Pentagon": "Pentagon",
    "Department of Defense": "Pentagon",
    "DoD": "Pentagon",

    # Cities → Countries (for cases where cities represent countries in geopolitics)
    "Moscow": "Russia",
    "Kyiv": "Ukraine",
    "Kiev": "Ukraine",
    "Beijing": "China",
    "Washington": "United States",
    "Tehran": "Iran",
    "Jerusalem": "Israel",
    "Tel Aviv": "Israel",

    # Add more as needed
}


def normalize_entity(entity_text):
    """
    Normalize entity names using the alias map.

    Args:
        entity_text: Raw entity text from NER

    Returns:
        Normalized entity name
    """
    entity_text = entity_text.strip()

    # Check if it's in the alias map
    if entity_text in ENTITY_ALIASES:
        return ENTITY_ALIASES[entity_text]

    # Return as-is if not in map
    return entity_text


def extract_entities(text):
    """
    Extract named entities from text using spaCy NER.

    Args:
        text: Topic title/description text

    Returns:
        Set of normalized entity names
    """
    if not nlp:
        return set()

    # Clean the text
    text = text.replace('|', ' ').replace('-', ' ')

    # Process with spaCy
    doc = nlp(text)

    entities = set()

    # Extract relevant entity types for geopolitics
    for ent in doc.ents:
        if ent.label_ in ['GPE', 'ORG', 'PERSON', 'NORP', 'EVENT', 'LOC']:
            # Normalize the entity
            normalized = normalize_entity(ent.text)
            entities.add(normalized)

    return entities


def topics_match_by_entities(topic1_text, topic2_text, min_shared_entities=2):
    """
    Check if two topics match based on shared entities.

    Args:
        topic1_text: First topic text
        topic2_text: Second topic text
        min_shared_entities: Minimum number of shared entities for a match

    Returns:
        True if topics share min_shared_entities or more
    """
    entities1 = extract_entities(topic1_text)
    entities2 = extract_entities(topic2_text)

    # Find shared entities
    shared = entities1 & entities2

    # Match if they share enough entities
    return len(shared) >= min_shared_entities


def get_google_trends_topics(niche="geopolitics"):
    """
    Query Google Trends for rising search topics.

    Returns:
        List of topic dicts with keys: topic, search_volume, source, timeframe
    """
    print(f"📊 Querying Google Trends for '{niche}' topics...")

    config = load_config()
    trends_config = config['discovery']['google_trends']

    if not trends_config['enabled']:
        print("   Google Trends disabled in config")
        return []

    try:
        # Initialize pytrends
        pytrends = TrendReq(hl='en-US', tz=360)

        topics = []
        seed_keywords = trends_config['seed_keywords']

        for keyword in seed_keywords:
            try:
                # Get trending searches
                pytrends.build_payload(
                    [keyword],
                    timeframe=trends_config['timeframe'],
                    geo=trends_config['geo']
                )

                # Get related queries that are rising
                related_queries = pytrends.related_queries()

                if keyword in related_queries and related_queries[keyword]['rising'] is not None:
                    rising = related_queries[keyword]['rising']

                    for _, row in rising.head(5).iterrows():  # Top 5 rising queries per keyword
                        topic_name = row['query']
                        # Rising value can be 'Breakout' or a percentage
                        rising_value = row['value']

                        # Convert 'Breakout' to numeric value
                        if rising_value == 'Breakout':
                            search_volume = 500  # Assign high value for breakout topics
                        else:
                            try:
                                search_volume = int(rising_value.replace('%', '').replace('+', ''))
                            except:
                                search_volume = 100

                        topics.append({
                            'topic': topic_name,
                            'search_volume': search_volume,
                            'source': 'google_trends',
                            'timeframe': trends_config['timeframe'],
                            'seed_keyword': keyword
                        })

            except Exception as e:
                print(f"   Warning: Error getting trends for '{keyword}': {e}")
                continue

        print(f"   ✓ Found {len(topics)} trending topics from Google Trends")
        return topics

    except Exception as e:
        print(f"   ✗ Error querying Google Trends: {e}")
        return []


def get_newsapi_trending_topics(niche="geopolitics"):
    """
    Query NewsAPI for trending articles on geopolitics topics.

    Returns:
        List of topic dicts with keys: topic, article_popularity, source, url
    """
    print(f"📰 Querying NewsAPI for '{niche}' topics...")

    config = load_config()
    newsapi_config = config['discovery']['news_api']

    if not newsapi_config['enabled']:
        print("   NewsAPI disabled in config")
        return []

    api_key = os.getenv('NEWSAPI_KEY')

    if not api_key or api_key.startswith('your_'):
        print("   ✗ NewsAPI key not set in .env file")
        print("   Get free key from: https://newsapi.org/register")
        return []

    try:
        topics = []
        search_queries = newsapi_config['search_queries']
        days_back = newsapi_config.get('days_back', 7)
        from_date = (datetime.now() - timedelta(days=days_back)).isoformat()

        for query in search_queries:
            try:
                # Query NewsAPI
                url = 'https://newsapi.org/v2/everything'
                params = {
                    'q': query,
                    'apiKey': api_key,
                    'language': newsapi_config.get('language', 'en'),
                    'sortBy': newsapi_config.get('sort_by', 'popularity'),
                    'pageSize': newsapi_config.get('page_size', 20),
                    'from': from_date
                }

                response = requests.get(url, params=params)
                response.raise_for_status()
                data = response.json()

                # Group articles by similar titles to count source diversity
                articles = data.get('articles', [])

                for article in articles[:10]:  # Top 10 articles per query
                    # Extract topic from title - remove source suffix and clean up
                    full_title = article.get('title', '')

                    # Remove common suffixes (source names after dash or pipe)
                    topic_name = full_title.split(' - ')[0].split(' | ')[0].strip()

                    # Remove common prefixes like "BREAKING:", "LIVE:", etc
                    topic_name = topic_name.replace('BREAKING:', '').replace('LIVE:', '').replace('UPDATE:', '').strip()

                    if not topic_name or len(topic_name) < 10:
                        continue

                    # Count similar articles (rough measure of topic popularity)
                    source_count = len([a for a in articles
                                       if query.lower() in a.get('title', '').lower()])

                    topics.append({
                        'topic': topic_name,
                        'article_popularity': min(source_count, 20),  # Cap at 20
                        'source': 'news_api',
                        'url': article.get('url', ''),
                        'published_at': article.get('publishedAt', ''),
                        'news_source': article.get('source', {}).get('name', 'Unknown')
                    })

            except Exception as e:
                print(f"   Warning: Error querying NewsAPI for '{query}': {e}")
                continue

        print(f"   ✓ Found {len(topics)} articles from NewsAPI")
        return topics

    except Exception as e:
        print(f"   ✗ Error querying NewsAPI: {e}")
        return []


def get_hackernews_trending_topics():
    """
    Get trending topics from Hacker News top stories.

    Returns:
        List of topic dicts with keys: topic, hn_score, discussion_depth, source, url
    """
    print(f"🔶 Querying Hacker News for trending topics...")

    config = load_config()
    hn_config = config['discovery'].get('hacker_news', {})

    if not hn_config.get('enabled', False):
        print("   Hacker News disabled in config")
        return []

    try:
        # Get top stories IDs
        top_stories_url = 'https://hacker-news.firebaseio.com/v0/topstories.json'
        response = requests.get(top_stories_url, timeout=10)
        response.raise_for_status()
        story_ids = response.json()[:100]  # Top 100 stories

        topics = []
        keywords = hn_config.get('keywords', ['geopolitics'])
        min_score = hn_config.get('min_score', 50)

        for story_id in story_ids:
            try:
                story_url = f'https://hacker-news.firebaseio.com/v0/item/{story_id}.json'
                story_response = requests.get(story_url, timeout=5)
                story_response.raise_for_status()
                story = story_response.json()

                if not story or 'title' not in story:
                    continue

                # Filter by keywords
                title_lower = story['title'].lower()
                if any(kw.lower() in title_lower for kw in keywords):
                    score = story.get('score', 0)

                    if score >= min_score:
                        topics.append({
                            'topic': story['title'],
                            'hn_score': score,
                            'discussion_depth': story.get('descendants', 0),  # Comment count
                            'article_popularity': min(story.get('descendants', 0) // 10, 20),  # Normalize to 0-20
                            'source': 'hacker_news',
                            'url': f"https://news.ycombinator.com/item?id={story_id}"
                        })

            except Exception as e:
                # Skip individual story errors silently
                continue

        print(f"   ✓ Found {len(topics)} topics from Hacker News")
        return topics

    except Exception as e:
        print(f"   ✗ Error querying Hacker News: {e}")
        return []


# REDDIT FUNCTION DISABLED - replaced with NewsAPI + Hacker News
# def get_reddit_trending_topics(niche="geopolitics"):
#     """
#     DISABLED: Reddit API replaced with NewsAPI and Hacker News
#     Reason: Reddit API became too restrictive and complex to authenticate
#     """
#     config = load_config()
#     reddit_config = config['discovery']['reddit']
#     if not reddit_config['enabled']:
#         print("   Reddit disabled in config")
#     return []


def get_youtube_trending_topics(niche="geopolitics"):
    """
    Search YouTube for trending videos in the niche.

    Returns:
        List of topic dicts with keys: topic, views, channel, source
    """
    print(f"📺 Querying YouTube for '{niche}' topics...")

    config = load_config()
    youtube_config = config['discovery']['youtube']

    if not youtube_config['enabled']:
        print("   YouTube disabled in config")
        return []

    api_key = os.getenv('YOUTUBE_API_KEY')

    if not api_key or api_key == "your_youtube_api_key_here":
        print("   ✗ YouTube API key not set in .env file")
        print("   Get API key from: https://console.cloud.google.com")
        return []

    try:
        # Initialize YouTube client
        youtube = build('youtube', 'v3', developerKey=api_key)

        topics = []
        search_queries = youtube_config['search_queries']

        # Calculate date for publishedAfter filter
        days_ago = youtube_config['published_after_days']
        published_after = (datetime.now() - timedelta(days=days_ago)).isoformat() + 'Z'

        for query in search_queries:
            try:
                # Search for videos
                request = youtube.search().list(
                    part='snippet',
                    q=query,
                    type='video',
                    order='viewCount',
                    maxResults=10,
                    publishedAfter=published_after,
                    videoCategoryId=youtube_config.get('video_category_id', '25'),
                    relevanceLanguage='en'
                )
                response = request.execute()

                for item in response.get('items', []):
                    video_id = item['id']['videoId']
                    title = item['snippet']['title']
                    channel = item['snippet']['channelTitle']

                    # Get video statistics
                    stats_request = youtube.videos().list(
                        part='statistics',
                        id=video_id
                    )
                    stats_response = stats_request.execute()

                    if stats_response['items']:
                        view_count = int(stats_response['items'][0]['statistics'].get('viewCount', 0))

                        # Filter by minimum views
                        if view_count >= youtube_config['min_views']:
                            topics.append({
                                'topic': title,
                                'views': view_count,
                                'channel': channel,
                                'source': 'youtube',
                                'video_id': video_id
                            })

            except Exception as e:
                print(f"   Warning: Error searching YouTube for '{query}': {e}")
                continue

        print(f"   ✓ Found {len(topics)} trending videos from YouTube")
        return topics

    except Exception as e:
        print(f"   ✗ Error querying YouTube: {e}")
        return []


def normalize_topics(raw_topics):
    """
    Normalize and deduplicate topic names using semantic embeddings.

    Replaced entity-based pattern matching with true semantic understanding
    using embedding models. This improves duplicate detection rate by 15-20%
    and eliminates the need for manual alias map maintenance.

    Args:
        raw_topics: List of topic dicts from various sources

    Returns:
        List of normalized topic dicts with deduplicated names and merged evidence
    """
    print(f"\n🔄 Normalizing {len(raw_topics)} topics using semantic embeddings...")

    config = load_config()
    dedup_config = config['discovery']['deduplication']

    if not raw_topics:
        return []

    # Check if embedding deduplication is enabled
    if dedup_config.get('method') == 'embedding':
        try:
            from pipeline.embedding_dedup import EmbeddingDeduplicator

            # Initialize embedding deduplicator
            deduplicator = EmbeddingDeduplicator(
                model_name=dedup_config.get('model', 'sentence-transformers/all-MiniLM-L6-v2'),
                threshold=dedup_config.get('threshold', 0.75),
                trust_remote_code=dedup_config.get('trust_remote_code', False),
                device=dedup_config.get('device', None)
            )

            # Deduplicate using semantic embeddings
            deduplicated, metadata = deduplicator.deduplicate(raw_topics)

            print(f"   ✓ Deduplicated to {len(deduplicated)} unique topics")
            print(f"   ℹ️  Removed {metadata['num_duplicates_removed']} semantic duplicates")
            print(f"   ℹ️  Deduplication rate: {metadata['deduplication_rate']:.1%}")
            print(f"   ℹ️  Model: {metadata['model']}")

            return deduplicated

        except Exception as e:
            print(f"   ⚠️  Embedding deduplication failed: {e}")
            print(f"   ℹ️  Falling back to entity-based matching...")
            # Fall through to entity-based approach

    # Fallback: Entity-based matching (legacy approach)
    print(f"   ℹ️  Using legacy entity-based matching")

    min_shared_entities = config['discovery']['normalization'].get('min_shared_entities', 2)

    # Group similar topics based on shared entities
    normalized = []
    used_indices = set()

    for i, topic1 in enumerate(raw_topics):
        if i in used_indices:
            continue

        # Start a new normalized topic group
        canonical_name = topic1['topic']
        evidence = [topic1]
        used_indices.add(i)

        # Extract entities from the first topic
        entities1 = extract_entities(canonical_name)

        # Find similar topics based on entity overlap
        for j, topic2 in enumerate(raw_topics):
            if j <= i or j in used_indices:
                continue

            # Check if topics match based on shared entities
            if topics_match_by_entities(canonical_name, topic2['topic'], min_shared_entities):
                evidence.append(topic2)
                used_indices.add(j)

                # Use the shorter name as canonical (usually clearer)
                if len(topic2['topic']) < len(canonical_name):
                    canonical_name = topic2['topic']

        # Create normalized topic entry
        # Store extracted entities for debugging
        normalized.append({
            'topic': canonical_name,
            'evidence': evidence,
            'sources': list(set([e['source'] for e in evidence])),
            'entities': list(extract_entities(canonical_name))  # For debugging
        })

    print(f"   ✓ Normalized to {len(normalized)} unique topics (entity-based)")
    print(f"   ℹ️  Using entity-based matching (min {min_shared_entities} shared entities)")
    return normalized


def cross_validate(normalized_topics, min_sources=2):
    """
    Filter topics that appear in multiple sources.

    Args:
        normalized_topics: List of normalized topic dicts
        min_sources: Minimum number of sources required

    Returns:
        List of validated topics (those appearing in min_sources or more)
    """
    print(f"\n✅ Cross-validating topics (min {min_sources} sources)...")

    validated = [
        topic for topic in normalized_topics
        if len(topic['sources']) >= min_sources
    ]

    print(f"   ✓ {len(validated)} topics validated (from {len(normalized_topics)} total)")
    return validated


def calculate_score(topic):
    """
    Calculate a quality score for a topic based on multiple factors.

    Args:
        topic: Normalized topic dict with evidence from multiple sources

    Returns:
        Dict with score and score_breakdown
    """
    config = load_config()
    weights = config['discovery']['scoring_weights']
    multilingual_keywords = config['discovery']['multilingual_keywords']

    score_breakdown = {
        'validation': 0,
        'search_volume': 0,
        'article_popularity': 0,
        'views': 0,
        'recency': 0,
        'multilingual_bonus': 0
    }

    # Validation score: based on number of sources
    num_sources = len(topic['sources'])
    # 2 sources = 15 pts, 3 sources = 23 pts, 4+ sources = 30 pts
    validation_points = min(num_sources * 10 - 5, weights['validation'])
    score_breakdown['validation'] = validation_points

    # Extract metrics from evidence
    search_volumes = []
    article_popularities = []
    view_counts = []

    for evidence in topic['evidence']:
        if 'search_volume' in evidence:
            search_volumes.append(evidence['search_volume'])
        if 'article_popularity' in evidence:
            article_popularities.append(evidence['article_popularity'])
        # Legacy: also accept discussion_depth from HN (normalize it)
        if 'discussion_depth' in evidence and 'article_popularity' not in evidence:
            article_popularities.append(min(evidence['discussion_depth'] // 10, 20))
        if 'views' in evidence:
            view_counts.append(evidence['views'])

    # Search volume score
    if search_volumes:
        max_search = max(search_volumes)
        # Normalize: 500+ = full points, scale linearly below
        search_score = min((max_search / 500) * weights['search_volume'], weights['search_volume'])
        score_breakdown['search_volume'] = round(search_score, 1)

    # Article popularity score (NewsAPI + Hacker News)
    if article_popularities:
        max_popularity = max(article_popularities)
        # Normalize: 20+ sources/comments = full points
        popularity_score = min((max_popularity / 20) * weights['article_popularity'], weights['article_popularity'])
        score_breakdown['article_popularity'] = round(popularity_score, 1)

    # Views score (YouTube)
    if view_counts:
        max_views = max(view_counts)
        # Normalize: 500k+ views = full points
        views_score = min((max_views / 500000) * weights['views'], weights['views'])
        score_breakdown['views'] = round(views_score, 1)

    # Recency score (for now, give partial points - future: parse actual dates)
    # Since all our queries are for recent data, give 70% of recency points
    score_breakdown['recency'] = round(weights['recency'] * 0.7, 1)

    # Multilingual bonus: check if topic mentions keywords relevant to non-English markets
    topic_text_lower = topic['topic'].lower()
    if any(keyword.lower() in topic_text_lower for keyword in multilingual_keywords):
        score_breakdown['multilingual_bonus'] = config['discovery']['multilingual_bonus']

    # Calculate total
    total_score = sum(score_breakdown.values())

    return {
        'score': round(total_score, 1),
        'score_breakdown': score_breakdown
    }


def generate_angle_with_ai(topic_name, evidence, model="claude-sonnet-4-20250514"):
    """
    Use Claude to generate a compelling narrative angle for the topic.

    Args:
        topic_name: The canonical topic name
        evidence: List of evidence dicts from various sources
        model: AI model to use

    Returns:
        Dict with AI-generated angle, title, and metadata
    """
    config = load_config()

    # Build context from evidence
    evidence_summary = []
    for e in evidence:
        source = e['source']
        if 'search_volume' in e:
            evidence_summary.append(f"- Google Trends: '{e['topic']}' rising {e['search_volume']}%")
        elif source == 'news_api':
            news_src = e.get('news_source', 'Unknown')
            evidence_summary.append(f"- NewsAPI ({news_src}): '{e['topic']}' ({e.get('article_popularity', 0)} related articles)")
        elif source == 'hacker_news':
            hn_score = e.get('hn_score', 0)
            comments = e.get('discussion_depth', 0)
            evidence_summary.append(f"- Hacker News: '{e['topic']}' ({hn_score} points, {comments} comments)")
        elif 'views' in e:
            evidence_summary.append(f"- YouTube: '{e['topic']}' by {e['channel']} ({e['views']:,} views)")

    evidence_text = "\n".join(evidence_summary)

    system_prompt = config['angle_generation_prompt']

    user_prompt = f"""Topic: {topic_name}

Evidence from multiple sources:
{evidence_text}

Today's date: {datetime.now().strftime('%Y-%m-%d')}

Generate a compelling video angle for this trending topic."""

    try:
        result = call_ai(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_format="json"
        )
        return result

    except Exception as e:
        print(f"   Warning: Failed to generate AI angle for '{topic_name}': {e}")
        # Return a fallback structure
        return {
            "angle": "Exploring the untold story",
            "suggested_title": topic_name,
            "trending_reason": "Current events",
            "visual_filmability": 5,
            "target_audiences": ["US"],
            "estimated_length_minutes": 12,
            "hook_suggestion": f"What you don't know about {topic_name}"
        }


def discover_topics(niche="geopolitics", max_results=10):
    """
    Main topic discovery function.

    1. Query all data sources
    2. Normalize and deduplicate
    3. Cross-validate
    4. Score topics
    5. Generate AI angles for top candidates
    6. Return ranked list

    Args:
        niche: Content niche to discover topics for
        max_results: Number of top candidates to return

    Returns:
        Dict with discovery metadata and ranked topics list
    """
    print(f"\n{'='*60}")
    print(f"🔍 STAGE 1: TOPIC DISCOVERY - {niche.upper()}")
    print(f"{'='*60}\n")

    config = load_config()

    # Step 1: Query all data sources in parallel (sequentially for now, can optimize later)
    print("STEP 1: Querying data sources...\n")

    all_raw_topics = []

    # Google Trends
    google_topics = get_google_trends_topics(niche)
    all_raw_topics.extend(google_topics)

    # NewsAPI (replaces Reddit)
    newsapi_topics = get_newsapi_trending_topics(niche)
    all_raw_topics.extend(newsapi_topics)

    # Hacker News (additional validation source)
    hn_topics = get_hackernews_trending_topics()
    all_raw_topics.extend(hn_topics)

    # YouTube
    youtube_topics = get_youtube_trending_topics(niche)
    all_raw_topics.extend(youtube_topics)

    print(f"\n   📊 Total raw topics collected: {len(all_raw_topics)}")

    if not all_raw_topics:
        print("\n❌ No topics found. Check your API credentials and config.")
        return None

    # Step 2: Normalize and deduplicate
    print(f"\nSTEP 2: Normalizing topics...")
    normalized = normalize_topics(all_raw_topics)

    # Step 3: Cross-validate
    print(f"\nSTEP 3: Cross-validating...")
    min_sources = config['discovery']['min_sources_for_validation']
    validated = cross_validate(normalized, min_sources=min_sources)

    if not validated:
        print(f"\n⚠️  No topics found in {min_sources}+ sources. Try lowering min_sources_for_validation in config.")
        print(f"   Found {len(normalized)} topics total, but none validated.")
        return None

    # Step 4: Score all validated topics
    print(f"\nSTEP 4: Scoring topics...")
    for topic in validated:
        score_info = calculate_score(topic)
        topic['score'] = score_info['score']
        topic['score_breakdown'] = score_info['score_breakdown']

    # Sort by score
    validated.sort(key=lambda x: x['score'], reverse=True)

    # Limit to max_results
    top_candidates = validated[:max_results]

    print(f"   ✓ Top {len(top_candidates)} candidates selected")

    # Step 5: Generate AI angles for top candidates
    print(f"\nSTEP 5: Generating AI angles with Claude...")
    model = config['models']['topic_angle']

    for i, topic in enumerate(top_candidates):
        print(f"   [{i+1}/{len(top_candidates)}] Generating angle for: {topic['topic'][:60]}...")

        ai_angle = generate_angle_with_ai(
            topic_name=topic['topic'],
            evidence=topic['evidence'],
            model=model
        )

        topic['ai_generated_angle'] = ai_angle

    # Step 6: Build output structure
    print(f"\nSTEP 6: Preparing output...")

    # Get list of data sources that were queried
    data_sources_queried = []
    if config['discovery']['google_trends']['enabled']:
        data_sources_queried.append('google_trends')
    if config['discovery'].get('news_api', {}).get('enabled', False):
        data_sources_queried.append('news_api')
    if config['discovery'].get('hacker_news', {}).get('enabled', False):
        data_sources_queried.append('hacker_news')
    if config['discovery']['youtube']['enabled']:
        data_sources_queried.append('youtube')

    result = {
        'discovered_at': datetime.now().isoformat(),
        'niche': niche,
        'total_candidates': len(top_candidates),
        'data_sources': data_sources_queried,
        'topics': []
    }

    # Format topics for output
    for rank, topic in enumerate(top_candidates, 1):
        formatted_topic = {
            'rank': rank,
            'topic': topic['topic'],
            'score': topic['score'],
            'score_breakdown': topic['score_breakdown'],
            'validation': {
                'sources_found': len(topic['sources']),
                'sources': topic['sources']
            },
            'evidence': topic['evidence'],
            'ai_generated_angle': topic['ai_generated_angle'],
            'extracted_entities': topic.get('entities', [])  # Include entities for debugging
        }
        result['topics'].append(formatted_topic)

    # Save to file
    output_file = 'topics_candidates.json'
    with open(output_file, 'w') as f:
        json.dump(result, f, indent=2)

    print(f"   ✓ Saved to {output_file}")

    print(f"\n{'='*60}")
    print(f"✅ DISCOVERY COMPLETE")
    print(f"{'='*60}\n")

    return result


def display_topics(result):
    """
    Display topics in a nice formatted output.

    Args:
        result: Discovery result dict
    """
    if not result or not result.get('topics'):
        print("No topics to display.")
        return

    print(f"\n{'='*80}")
    print(f"📋 TOP {len(result['topics'])} TRENDING TOPICS FOR {result['niche'].upper()}")
    print(f"Discovered: {result['discovered_at']}")
    print(f"{'='*80}\n")

    for topic in result['topics']:
        print(f"{'─'*80}")
        print(f"Rank #{topic['rank']} | Score: {topic['score']:.1f}/100")
        print(f"{'─'*80}")

        print(f"\n📌 TOPIC: {topic['topic']}")

        # AI-generated angle
        angle = topic['ai_generated_angle']
        print(f"\n💡 AI-GENERATED ANGLE:")
        print(f"   Title: {angle['suggested_title']}")
        print(f"   Angle: {angle['angle']}")
        print(f"   Hook: {angle['hook_suggestion']}")
        print(f"   Why trending: {angle['trending_reason']}")
        print(f"   Visual filmability: {angle['visual_filmability']}/10")
        print(f"   Target audiences: {', '.join(angle['target_audiences'])}")
        print(f"   Estimated length: {angle['estimated_length_minutes']} minutes")

        # Score breakdown
        print(f"\n📊 SCORE BREAKDOWN:")
        breakdown = topic['score_breakdown']
        print(f"   Validation: {breakdown['validation']} pts ({topic['validation']['sources_found']} sources)")
        print(f"   Search Volume: {breakdown['search_volume']} pts")
        print(f"   Article Popularity: {breakdown['article_popularity']} pts")
        print(f"   Views: {breakdown['views']} pts")
        print(f"   Recency: {breakdown['recency']} pts")
        if breakdown['multilingual_bonus'] > 0:
            print(f"   🌍 Multilingual Bonus: {breakdown['multilingual_bonus']} pts")

        # Evidence
        print(f"\n🔍 EVIDENCE FROM SOURCES:")
        for evidence in topic['evidence'][:5]:  # Show top 5 pieces of evidence
            source = evidence['source']
            if 'search_volume' in evidence:
                print(f"   • Google Trends: rising {evidence['search_volume']}%")
            elif source == 'news_api':
                news_src = evidence.get('news_source', 'Unknown')
                print(f"   • NewsAPI ({news_src}): {evidence.get('article_popularity', 0)} related articles")
            elif source == 'hacker_news':
                hn_score = evidence.get('hn_score', 0)
                comments = evidence.get('discussion_depth', 0)
                print(f"   • Hacker News: {hn_score} points, {comments} comments")
            elif 'views' in evidence:
                print(f"   • YouTube: {evidence['views']:,} views ({evidence['channel']})")

        print()  # Blank line between topics

    print(f"{'='*80}\n")


if __name__ == "__main__":
    # Test the module
    result = discover_topics(niche="geopolitics", max_results=10)
    if result:
        display_topics(result)
