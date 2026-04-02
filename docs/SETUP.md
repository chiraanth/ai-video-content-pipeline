# Setup Guide

Follow these steps to get the pipeline running.

## Step 1: Install Dependencies

```bash
# Create virtual environment
python3 -m venv venv

# Activate it
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install packages
pip install -r requirements.txt
```

## Step 2: Get API Keys

You need API keys from three services. All have free tiers suitable for testing.

### 🔑 Reddit API (Free, Required)

**Why**: Discover trending topics from geopolitics subreddits

**How to get**:
1. Go to https://www.reddit.com/prefs/apps
2. Scroll to bottom, click "create another app..."
3. Fill in:
   - **Name**: ai-video-pipeline
   - **Type**: Select "script"
   - **Description**: Topic discovery for video pipeline
   - **About URL**: (leave blank)
   - **Redirect URI**: http://localhost:8080
4. Click "create app"
5. Copy values:
   - **client_id**: The string under "personal use script" (looks like: abc123XYZ)
   - **client_secret**: The "secret" field (looks like: xyz789ABC)

**Add to .env**:
```
REDDIT_CLIENT_ID=your_client_id_here
REDDIT_CLIENT_SECRET=your_client_secret_here
```

### 🔑 YouTube Data API v3 (Free, Required)

**Why**: Discover trending geopolitics videos

**Free tier**: 10,000 quota units/day (~100 searches/day)

**How to get**:
1. Go to https://console.cloud.google.com
2. Create a new project (or select existing)
3. Enable "YouTube Data API v3":
   - Search for "YouTube Data API v3" in the search bar
   - Click on it
   - Click "Enable"
4. Create credentials:
   - Click "Create Credentials"
   - Select "API Key"
   - Copy the generated key
5. (Optional) Restrict the key:
   - Click "Edit API Key"
   - Under "API restrictions" → Select "YouTube Data API v3"
   - Save

**Add to .env**:
```
YOUTUBE_API_KEY=your_youtube_api_key_here
```

### 🔑 Claude API (Paid, Required)

**Why**: Generate compelling angles for discovered topics

**Cost**: ~$0.11 per discovery run (10 topics)

**How to get**:
1. Go to https://console.anthropic.com
2. Sign up / Log in
3. Go to "API Keys" section
4. Create a new key
5. Copy the key (starts with `sk-ant-`)
6. Add credits to your account ($5 minimum)

**Add to .env**:
```
ANTHROPIC_API_KEY=sk-ant-your_key_here
```

## Step 3: Verify Setup

Check if your API keys are working:

```bash
# Activate venv if not already
source venv/bin/activate

# Test the pipeline
python -m pipeline.runner --run discover --niche geopolitics --max-results 5
```

**Expected output**:
- Should query Google Trends, Reddit, and YouTube
- Should find 5-10 trending topics
- Should generate AI angles with Claude
- Should save to `topics_candidates.json`

**If you see errors**:
- "ANTHROPIC_API_KEY not set" → Check .env file, make sure key starts with `sk-ant-`
- "Reddit API credentials not set" → Check .env file, verify client_id and secret
- "YouTube API key not set" → Check .env file, verify API key
- "No topics found" → This is normal if the niche is too narrow or APIs have no recent data

## Step 4: Try Selecting a Topic

```bash
# List available topics
cat topics_candidates.json | jq '.topics[] | "\(.rank). \(.topic) (Score: \(.score))"'

# Select #1 topic
python -m pipeline.runner --select-topic 1
```

This creates a project directory under `projects/` with a `topic.json` file.

## Step 5: Configuration (Optional)

Edit `config.yaml` to customize:

- **Scoring weights**: Change importance of search volume vs discussion vs views
- **Data sources**: Add/remove subreddits, change YouTube search queries
- **Discovery settings**: Change minimum sources for validation
- **Multilingual keywords**: Add keywords for bonus scoring

## Troubleshooting

### Reddit API Error: 401 Unauthorized

Your client_id or client_secret is wrong. Double-check:
1. You selected "script" type when creating the Reddit app
2. You copied the entire client_id (the string under "personal use script")
3. You copied the entire secret (the "secret" field)

### YouTube API Error: 403 Forbidden

Either:
1. YouTube Data API v3 is not enabled in your Google Cloud project
2. Your API key is restricted to other APIs

Go to Google Cloud Console → APIs & Services → Library → Search "YouTube Data API v3" → Enable

### Claude API Error: Invalid API Key

Make sure:
1. Your key starts with `sk-ant-`
2. You have credits in your Anthropic account
3. The key is copied correctly (no extra spaces)

### "No topics validated"

This means no topics appeared in 2+ sources. Try:
1. Lower `min_sources_for_validation` in `config.yaml` from 2 to 1
2. Increase `max_results` to get more candidates: `--max-results 20`
3. Try a different niche: `--niche "military history"`

### ImportError: No module named 'xyz'

Activate your virtual environment:
```bash
source venv/bin/activate
```

Then reinstall:
```bash
pip install -r requirements.txt
```

## Cost Breakdown

**Free during testing**:
- Reddit API: Free unlimited
- YouTube API: 10,000 units/day free (enough for 100 searches/day)
- Google Trends: Free unlimited

**Paid for production**:
- Claude API: ~$0.11 per discovery run
  - 10 topics × ~1,500 tokens × $0.003/1K input + $0.015/1K output
  - Running discovery daily = ~$3.30/month
  - Running discovery 3x/week = ~$1.50/month

**Total cost for Stage 1**: ~$1.50-3.50/month depending on frequency

## Next Steps

Once Stage 1 is working:
1. Review the discovered topics quality
2. Tune scoring weights in `config.yaml` if needed
3. Wait for Stage 2 (Research) implementation
4. Or start implementing Stage 2 yourself using the blueprint in CLAUDE.md

## Support

If you get stuck:
1. Check this guide first
2. Read the error message carefully
3. Check `CLAUDE.md` for architecture details
4. Check `README.md` for usage examples
