# AI Video Content Pipeline

**Automated multi-language video content generation for YouTube**

A modular Python pipeline that discovers trending topics, researches them deeply, writes compelling scripts in multiple languages, collects visual assets, generates voiceover, assembles videos, and publishes to YouTube.

**Target Content**: Faceless YouTube explainer videos (geopolitics, history, economics) like Fern, CaspianReport, RealLifeLore.

**Key Innovation**: One research pass → 5 localized videos (English, Hindi, Urdu, Spanish, Arabic) → 5 YouTube channels from one unit of work.

---

## 🚀 Quick Start

### 1. Setup

```bash
# Clone/navigate to project
cd ai-video-content-pipeline

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure API Keys

Edit `.env` file and add your API keys:

```bash
# Reddit API (get from https://www.reddit.com/prefs/apps)
REDDIT_CLIENT_ID=your_client_id
REDDIT_CLIENT_SECRET=your_secret

# YouTube Data API v3 (get from Google Cloud Console)
YOUTUBE_API_KEY=your_api_key

# Claude API (get from https://console.anthropic.com)
ANTHROPIC_API_KEY=sk-ant-your_key
```

**Getting API Keys:**

- **Reddit**: Go to [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps) → Create App → Select "script" → Copy client_id and client_secret
- **YouTube**: Go to [Google Cloud Console](https://console.cloud.google.com) → Enable YouTube Data API v3 → Create credentials → Copy API key
- **Claude**: Go to [console.anthropic.com](https://console.anthropic.com) → Get API key

### 3. Discover Topics

```bash
python -m pipeline.runner --run discover --niche geopolitics
```

This will:
- Query Google Trends, Reddit, and YouTube for trending geopolitics topics
- Cross-validate topics across multiple sources
- Score each topic by quality (search volume, discussion depth, views, etc.)
- Use Claude AI to generate compelling angles for top 10 topics
- Save results to `topics_candidates.json`

### 4. Select a Topic

```bash
# Select the #1 ranked topic
python -m pipeline.runner --select-topic 1
```

This creates a project directory with `topic.json` containing all the metadata.

### 5. Continue Pipeline (Future Stages)

```bash
# Run research (Stage 2 - coming soon)
python -m pipeline.runner --project <project-name> --run research

# Run full pipeline (future)
python -m pipeline.runner --project <project-name> --run all --lang all
```

---

## 📋 Project Status

### ✅ Implemented

**Stage 1: Topic Discovery**
- Google Trends integration
- Reddit trending topics (r/geopolitics, r/worldnews, r/history)
- YouTube trending videos
- Multi-source cross-validation
- Topic scoring algorithm
- AI-powered angle generation with Claude

**Stage 2: Deep Research**
- Claude-powered comprehensive research synthesis
- Structured research output (hook, background, timeline, key figures, turning points)
- Source tracking for fact-checking

**Stage 3: Script Writing**
- Narrative generation with Claude
- Scene-by-scene breakdown with timing
- Visual cues and search queries per scene
- Documentary-style voice optimization

**Stage 3b: Multi-Language Localization**
- Cultural adaptation (not just translation) for Hindi, Urdu, Spanish, Arabic
- Region-specific reframing and context adjustment
- Natural idiom usage per language
- Maintains scene structure for asset reuse

**Stage 4: Asset Collection**
- Multi-source image search (Pexels, Pixabay, Unsplash, Wikimedia Commons)
- Intelligent deduplication using semantic embeddings
- Entity-aware image matching
- Vision API validation
- Automatic fallback across sources
- License tracking

### 🚧 In Progress

None currently.

### 📅 Planned

- **Stage 5**: Audio Generation (Edge TTS + ElevenLabs)
- **Stage 6**: Video Assembly (MoviePy + FFmpeg with Ken Burns effects)
- **Stage 7**: Publishing (YouTube API upload)

---

## 🏗️ Architecture

```
[1. Topic Discovery] → topic.json
        ↓
[2. Deep Research] → research.json
        ↓
[3. Script Writing] → script.json (English)
        ↓
[3b. Localization] → script_hi.json, script_ur.json, script_es.json, script_ar.json
        ↓
[4. Asset Collection] → assets/
        ↓
[5. Audio Generation] → audio/en/, audio/hi/, audio/ur/, audio/es/, audio/ar/
        ↓
[6. Video Assembly] → output_en.mp4, output_hi.mp4, output_ur.mp4, etc.
        ↓
[7. Publishing] → YouTube (5 channels)
```

Each stage reads input from the previous stage and writes its output. This allows:
- Full automation (run all stages end-to-end)
- Manual intervention (edit outputs between stages)
- Individual re-runs (re-run any single stage)
- Model swapping (use different AI models per stage)

---

## 📁 Directory Structure

```
ai-video-content-pipeline/
├── .env                    # API keys (git-ignored)
├── config.yaml             # Configuration (scoring weights, models, etc.)
├── requirements.txt        # Python dependencies
├── pipeline/
│   ├── runner.py          # CLI orchestrator
│   └── stage_topic.py     # Stage 1: Topic Discovery
├── utils/
│   └── ai_client.py       # Unified AI API wrapper
├── projects/              # Each video gets its own subdirectory
│   └── <project-name>/
│       ├── topic.json
│       ├── research.json  (future)
│       ├── script.json    (future)
│       └── ...
└── topics_candidates.json # Latest discovery results
```

---

## 🎯 Topic Discovery Details

### Data Sources

1. **Google Trends** (pytrends)
   - Rising search queries over last 7 days
   - Seed keywords: geopolitics, international relations, military conflict, etc.

2. **Reddit** (praw)
   - Hot posts from r/geopolitics, r/worldnews, r/history, r/CredibleDefense
   - Filters: minimum 500 upvotes, 50 comments

3. **YouTube** (YouTube Data API v3)
   - Trending videos from last 7 days
   - Searches: "geopolitics explained", "international news analysis", etc.
   - Filters: minimum 10,000 views

### Validation Strategy

Topics must appear in **2+ sources** to be validated. This filters noise and ensures genuine trending signals.

### Scoring Algorithm (0-100 points)

- **Validation** (30 pts): Number of sources topic appears in
- **Search Volume** (25 pts): Google Trends rising percentage
- **Discussion Depth** (20 pts): Reddit comment counts
- **Views** (15 pts): YouTube view counts
- **Recency** (10 pts): Freshness bonus

**Bonus**: +10 pts for topics relevant to India/Pakistan/Middle East (multilingual markets)

### AI Angle Generation

For top 10 topics, Claude generates:
- Compelling narrative angle
- Suggested video title (clickable, under 70 chars)
- Why it's trending right now
- Visual filmability score (1-10)
- Target audience markets
- Hook suggestion for opening

**Cost**: ~$0.11 per discovery run (10 topics × ~1,500 tokens each)

---

## ⚙️ Configuration

Edit `config.yaml` to customize:

- **Scoring weights**: Adjust importance of different factors
- **Data sources**: Enable/disable sources, configure filters
- **AI models**: Choose which Claude model to use per stage
- **Languages**: Enable/disable target languages for localization
- **Discovery settings**: Minimum sources for validation, max candidates, etc.

---

## 🌍 Multi-Language Strategy

The pipeline's business model relies on localization multiplier:

**One topic → One research → One English script → 4 localized adaptations → 5 videos → 5 YouTube channels**

### Target Languages (in priority order)

| Language | Code | Audience Size | YouTube CPM | Competition |
|----------|------|---------------|-------------|-------------|
| English  | en   | Global        | $7-15       | High        |
| Hindi    | hi   | 600M+ speakers| $1-3        | Low         |
| Urdu     | ur   | 230M+ speakers| $1-2        | Very low    |
| Spanish  | es   | 600M+ speakers| $3-8        | Medium      |
| Arabic   | ar   | 400M+ speakers| $5-15       | Low         |

### Why Localization, Not Translation

Localization adapts content culturally, not just linguistically:
- Reframes hooks for local relevance
- Adjusts context (removes obvious, adds necessary)
- Ties stories to local history/politics
- Uses natural idioms and expressions

**Result**: Content that feels native, not foreign.

---

## 💰 Revenue Model (Conservative Estimate at 6 months)

- English: 3 videos/week × 5,000 views × $7 CPM = ~$105/week
- Hindi: 3 videos/week × 8,000 views × $1.5 CPM = ~$36/week
- Urdu: 3 videos/week × 4,000 views × $1.5 CPM = ~$18/week
- Spanish: 3 videos/week × 5,000 views × $5 CPM = ~$75/week
- Arabic: 3 videos/week × 3,000 views × $10 CPM = ~$90/week

**Total**: ~$324/week = ~$1,300/month

These are conservative. Hindi/Urdu can get much higher views due to lower competition.

---

## 🛠️ Development Roadmap

### Phase 1: Foundation ✅
- [x] Project structure
- [x] Configuration system
- [x] AI client wrapper
- [x] CLI orchestrator

### Phase 2: Topic Discovery ✅
- [x] Google Trends integration
- [x] Reddit integration
- [x] YouTube integration
- [x] Topic normalization
- [x] Cross-validation
- [x] Scoring algorithm
- [x] AI angle generation

### Phase 3: Research & Script ✅
- [x] Deep research with Claude
- [x] Script writing with Claude
- [x] Scene breakdown

### Phase 4: Localization ✅
- [x] Hindi adaptation
- [x] Urdu adaptation
- [x] Spanish adaptation
- [x] Arabic adaptation

### Phase 5: Media Production (Partial ✅)
- [x] Asset collection (Pexels, Pixabay, Unsplash, Wikimedia)
- [x] Semantic deduplication
- [x] Vision validation
- [ ] Audio generation (Edge TTS)
- [ ] Video assembly (MoviePy)
- [ ] RTL text rendering

### Phase 6: Publishing
- [ ] YouTube upload
- [ ] Multi-channel support
- [ ] Thumbnail generation
- [ ] Short-form clip extraction

---

## 📝 Usage Examples

### Discover Topics
```bash
# Default geopolitics niche
python -m pipeline.runner --run discover

# Custom niche
python -m pipeline.runner --run discover --niche "dark history"

# Get more candidates
python -m pipeline.runner --run discover --max-results 20
```

### Select Topic and Create Project
```bash
# Select #1 topic and create project
python -m pipeline.runner --select-topic 1

# Select #5 topic
python -m pipeline.runner --select-topic 5
```

### Run Pipeline Stages
```bash
# Run research stage
python -m pipeline.runner --project <project-name> --run research

# Run script writing
python -m pipeline.runner --project <project-name> --run script

# Run localization for all languages
python -m pipeline.runner --project <project-name> --run localize --lang all

# Run localization for specific languages
python -m pipeline.runner --project <project-name> --run localize --lang hi,ur

# Run asset collection
python -m pipeline.runner --project <project-name> --run assets

# Run all stages 1-4 (topic through assets)
python -m pipeline.runner --project <project-name> --run all --lang all

# Force re-run a stage
python -m pipeline.runner --project <project-name> --run script --force
```

---

## 🐛 Troubleshooting

### "No topics found"

1. Check API credentials in `.env`
2. Ensure Reddit app is set to "script" type
3. Verify YouTube API is enabled in Google Cloud Console
4. Check API quota limits

### "No topics validated"

This means no topics appeared in 2+ sources. Try:
- Lowering `min_sources_for_validation` in `config.yaml`
- Expanding seed keywords
- Adding more subreddits
- Increasing time window

### "Failed to generate AI angle"

1. Check `ANTHROPIC_API_KEY` in `.env`
2. Verify you have API credits
3. Check Claude API status

---

## 📚 Technical Details

### Dependencies

- **anthropic**: Claude API client
- **pytrends**: Google Trends unofficial API
- **praw**: Reddit API wrapper
- **google-api-python-client**: YouTube Data API
- **fuzzywuzzy**: Fuzzy string matching for topic normalization
- **pyyaml**: Configuration file parsing
- **python-dotenv**: Environment variable management

### API Rate Limits

- **Google Trends**: No official limit (unofficial API, rate limit by timing requests)
- **Reddit**: 60 requests/minute
- **YouTube**: 10,000 quota units/day (~100 searches/day)
- **Claude**: See Anthropic pricing (charged per token)

---

## 🤝 Contributing

This is currently a personal project. Future: open for contributions.

---

## 📄 License

[To be determined]

---

## 🔗 Resources

- [CLAUDE.md](./CLAUDE.md) - Full project blueprint and architecture
- [Claude API Docs](https://docs.anthropic.com/)
- [Reddit API Docs](https://www.reddit.com/dev/api)
- [YouTube Data API Docs](https://developers.google.com/youtube/v3)
- [Google Trends](https://trends.google.com/)

---

**Built with Claude Code** 🤖
