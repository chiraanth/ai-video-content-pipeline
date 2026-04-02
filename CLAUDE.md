# AI Video Content Pipeline — Project Blueprint

## Project Overview

Build a modular, automated Python pipeline that discovers trending topics, researches them deeply, writes compelling video scripts, collects visual assets, generates voiceover audio, assembles finished videos, and optionally publishes them — all with manual override at every stage.

The target content style is "faceless" YouTube explainer videos: geopolitical history, dark history, economics, and "how did we get here" narratives tied to current events. Think channels like Fern, CaspianReport, RealLifeLore, Johnny Harris.

---

## Architecture — Modular Pipeline

The pipeline is a chain of independent stages. Each stage reads input from the previous stage's output file and writes its own output file. This means:
- The full pipeline can run end-to-end automatically
- The user can stop after ANY stage, manually edit the output, and resume from the next stage
- Any single stage can be re-run independently
- AI models can be swapped per stage without affecting others

```
[1. Topic Discovery] → topic.json
        ↓
[2. Deep Research] → research.json
        ↓
[3. Script Writing] → script.json (English, primary)
        ↓
[3b. Localization] → script_hi.json, script_ur.json, script_es.json, script_ar.json
        ↓
[4. Asset Collection] → assets/ (shared across languages, + localized text overlays)
        ↓
[5. Audio Generation] → audio/en/, audio/hi/, audio/ur/, audio/es/, audio/ar/
        ↓
[6. Video Assembly] → output_en.mp4, output_hi.mp4, output_ur.mp4, etc.
        ↓
[7. Publishing] → published.json (multi-channel: one YouTube channel per language)
```

### Directory Structure

```
ai-video-pipeline/
├── CLAUDE.md                  # This file — project instructions
├── config.yaml                # Global config (API keys, defaults, channel voice)
├── pipeline/
│   ├── __init__.py
│   ├── runner.py              # Orchestrates full pipeline or individual stages
│   ├── stage_topic.py         # Stage 1: Topic Discovery
│   ├── stage_research.py      # Stage 2: Deep Research
│   ├── stage_script.py        # Stage 3: Script Writing
│   ├── stage_localize.py      # Stage 3b: Script Localization (multi-language)
│   ├── stage_assets.py        # Stage 4: Asset Collection
│   ├── stage_audio.py         # Stage 5: Audio Generation (TTS)
│   ├── stage_video.py         # Stage 6: Video Assembly
│   └── stage_publish.py       # Stage 7: Publishing
├── prompts/
│   ├── research_system.md     # System prompt for research AI calls
│   ├── script_system.md       # System prompt for script writing AI calls
│   ├── scene_breakdown.md     # System prompt for breaking script into scenes
│   ├── localize_hi.md         # Localization prompt for Hindi
│   ├── localize_ur.md         # Localization prompt for Urdu
│   ├── localize_es.md         # Localization prompt for Spanish
│   └── localize_ar.md         # Localization prompt for Arabic
├── templates/
│   ├── intro_template.json    # Reusable intro structure
│   └── outro_template.json    # Reusable outro structure with CTA
├── projects/                  # Each video gets its own subdirectory
│   └── iran-us-history/
│       ├── topic.json
│       ├── research.json
│       ├── script.json         # English (primary)
│       ├── script_hi.json      # Hindi localized
│       ├── script_ur.json      # Urdu localized
│       ├── script_es.json      # Spanish localized
│       ├── script_ar.json      # Arabic localized
│       ├── assets/             # Shared visuals (images are language-agnostic)
│       ├── assets_text/        # Localized text overlay images per language
│       ├── audio/
│       │   ├── en/             # English voiceover
│       │   ├── hi/             # Hindi voiceover
│       │   ├── ur/             # Urdu voiceover
│       │   ├── es/             # Spanish voiceover
│       │   └── ar/             # Arabic voiceover
│       ├── output_en.mp4
│       ├── output_hi.mp4
│       ├── output_ur.mp4
│       ├── output_es.mp4
│       └── output_ar.mp4
├── utils/
│   ├── ai_client.py           # Unified wrapper for Claude/GPT/Gemini API calls
│   ├── tts.py                 # TTS wrapper (Edge TTS + ElevenLabs)
│   ├── image_search.py        # Pexels + Wikimedia image fetcher
│   ├── video_builder.py       # MoviePy/FFmpeg video assembly logic
│   ├── trending.py            # Google Trends / X API / YouTube trending scraper
│   └── localizer.py           # Localization helper: font loading, RTL support, text rendering
├── fonts/                     # Fonts for non-Latin scripts
│   ├── NotoSansDevanagari.ttf # Hindi
│   ├── NotoNastaliqUrdu.ttf   # Urdu (Nastaliq script)
│   ├── NotoSansArabic.ttf     # Arabic
│   └── NotoSans.ttf           # Latin (English, Spanish)
├── requirements.txt
└── README.md
```

---

## Stage Details

### Stage 1: Topic Discovery (`stage_topic.py`)

**Purpose:** Find trending topics that are good candidates for explainer videos.

**Data Sources (use one or more):**
- Google Trends API (pytrends library) — find rising search terms
- X/Twitter API — trending topics and hashtags (Grok is good at this too)
- YouTube Trending — scrape or use YouTube Data API v3 to find trending videos in news/education
- Reddit — monitor subreddits like r/worldnews, r/geopolitics, r/history for rising posts
- NewsAPI (newsapi.org) — free tier gives 100 requests/day for headlines

**Output format (`topic.json`):**
```json
{
  "topic": "Iran-US Relations",
  "trending_reason": "Current military tensions and airstrikes",
  "angle": "The 70-year friendship between Iran and the US that nobody talks about",
  "search_volume": "high",
  "competition": "medium",
  "suggested_title": "Iran and America Were BEST FRIENDS — What Happened?",
  "suggested_length_minutes": 12,
  "target_format": "documentary",
  "discovered_at": "2026-03-15T10:00:00Z"
}
```

**Implementation notes:**
- pytrends is the easiest starting point — `pip install pytrends`
- For YouTube trending, use `youtube-dl` or the YouTube Data API
- Consider a scoring function that ranks topics by: search volume × timeliness × visual availability × low competition
- Allow manual topic entry too (just write the JSON by hand)

---

### Stage 2: Deep Research (`stage_research.py`)

**Purpose:** Gather comprehensive factual information about the topic — historical context, key events, key figures, timeline, interesting angles.

**AI Model Strategy:**
- **Primary: Claude API (claude-sonnet-4-20250514)** — best at synthesizing complex history into structured research
- **Alternative: Gemini API** — good when you need very large context or Google Search grounding
- **For real-time context: Grok API** — best for understanding what specifically is trending and why right now

**How it works:**
1. Take the topic from `topic.json`
2. Send it to the AI with the research system prompt (from `prompts/research_system.md`)
3. The AI returns structured research organized into sections
4. Optionally, make multiple AI calls to research different aspects (e.g., one call for historical background, one for key figures, one for recent developments)
5. Save combined research to `research.json`

**Research System Prompt (save in `prompts/research_system.md`):**
```
You are a research assistant for a documentary video channel. Given a topic, produce comprehensive research organized as follows:

1. HOOK: A surprising, counterintuitive, or dramatic fact that grabs attention immediately
2. BACKGROUND: Essential context the viewer needs to understand the story (keep concise)
3. TIMELINE: Key events in chronological order with dates
4. KEY FIGURES: Important people involved, their roles, motivations
5. TURNING POINTS: The moments where everything changed — these are the dramatic peaks
6. CURRENT STATE: What's happening right now and why it matters
7. LESSER KNOWN FACTS: Surprising details most people don't know (these drive engagement)
8. SOURCES: Key source references for fact-checking

Be thorough but prioritize storytelling potential. Flag which facts are most dramatic or surprising — these will become the backbone of the script.

Return the research as a JSON object with these sections as keys.
```

**Output format (`research.json`):**
```json
{
  "topic": "Iran-US Relations",
  "hook": "In 1953, Iran's parliament gave the US President a 2,500-year-old Persian artifact as a friendship gift...",
  "background": "...",
  "timeline": [
    {"date": "1953", "event": "CIA-backed coup overthrows Mosaddegh", "dramatic_potential": "high"},
    {"date": "1979", "event": "Iranian Revolution", "dramatic_potential": "high"}
  ],
  "key_figures": [...],
  "turning_points": [...],
  "current_state": "...",
  "lesser_known_facts": [...],
  "sources": [...]
}
```

**Implementation notes:**
- Use the `ai_client.py` wrapper so you can easily switch between Claude/GPT/Gemini
- For Claude API: use `anthropic` Python SDK
- For GPT: use `openai` Python SDK
- For Gemini: use `google-generativeai` Python SDK
- Consider making 2-3 separate research calls for depth, then combining results
- Enable web search / grounding on whichever model supports it for up-to-date facts

---

### Stage 3: Script Writing (`stage_script.py`)

**Purpose:** Transform raw research into a compelling, ready-to-narrate video script with scene-by-scene breakdown.

**AI Model Strategy:**
- **Primary: Claude API** — strongest at narrative structure, maintaining voice, and writing scripts that sound natural when spoken aloud
- **Alternative: GPT-4o** — decent but tends toward a recognizable "AI voice"

**How it works:**
1. Read `research.json`
2. Send research + script system prompt to the AI
3. AI returns a full script broken into scenes
4. Each scene includes: narration text, suggested visuals, on-screen text, and timing
5. Save to `script.json`

**Script System Prompt (save in `prompts/script_system.md`):**
```
You are a scriptwriter for a documentary-style YouTube channel. Your scripts should:

VOICE & STYLE:
- Sound like a knowledgeable friend explaining something fascinating, not a textbook
- Use short, punchy sentences mixed with longer flowing ones for rhythm
- Open with the hook IMMEDIATELY — no "in this video we'll explore..." intros
- Use present tense for historical events to create immediacy ("It's 1953. The CIA has a problem.")
- Include rhetorical questions to maintain engagement
- Write for the EAR not the eye — these will be spoken aloud

STRUCTURE:
- Hook (0:00-0:30): The most dramatic/surprising element. Drop the viewer into the middle of the action.
- Context (0:30-2:00): Just enough background so the hook makes sense
- The Story (2:00-8:00): Chronological narrative with dramatic peaks every 2-3 minutes
- The Twist/Revelation (8:00-10:00): The part that reframes everything they just learned
- Current Relevance (10:00-11:00): Why this matters RIGHT NOW
- Outro + CTA (11:00-12:00): Thought-provoking closing question + subscribe prompt

SCENE FORMAT:
Return the script as a JSON array of scenes. Each scene object:
{
  "scene_number": 1,
  "timestamp_start": "0:00",
  "timestamp_end": "0:30",
  "narration": "The actual spoken words for this scene",
  "visual_description": "Description of what should be on screen",
  "on_screen_text": "Any text overlays (optional)",
  "visual_search_queries": ["search query 1 for finding images", "search query 2"],
  "mood": "tense / hopeful / dark / revelatory / etc"
}
```

**Output format (`script.json`):**
```json
{
  "title": "Iran and America Were BEST FRIENDS — What Happened?",
  "description": "YouTube description text with keywords...",
  "tags": ["iran", "usa", "history", "geopolitics"],
  "total_duration_estimate": "12:00",
  "thumbnail_concept": "Split image: 1953 handshake vs 2026 missiles",
  "scenes": [
    {
      "scene_number": 1,
      "timestamp_start": "0:00",
      "timestamp_end": "0:28",
      "narration": "It's 1953, and the Shah of Iran is about to hand the President of the United States a gift...",
      "visual_description": "Black and white photo of Shah meeting Eisenhower, slow zoom",
      "on_screen_text": "Tehran, 1953",
      "visual_search_queries": ["Shah Iran Eisenhower 1953 meeting", "Tehran 1950s"],
      "mood": "nostalgic"
    }
  ]
}
```

**Implementation notes:**
- The script system prompt is the MOST IMPORTANT part of the whole pipeline — spend time refining it
- Consider a two-pass approach: first generate the narrative, then break it into scenes
- Add a "reference_style" field in config.yaml where the user can describe the channel voice
- Script length rule of thumb: ~150 words per minute of video

---

### Stage 3b: Script Localization (`stage_localize.py`)

**Purpose:** Adapt the English script into multiple languages — NOT direct translation, but cultural adaptation that reframes the story for each audience.

**This is the core multiplier of the entire business.** One research + one English script → 4-5 localized scripts → 4-5 videos from one unit of work.

**Why adaptation, not translation:**
Direct translation produces content that feels foreign and generic. Adaptation produces content that feels like it was made FOR that audience. The difference:
- Translation: "Americans didn't know that Iran was once their closest ally"
- Hindi adaptation: "Bharat ke padosi Iran ka America ke saath ek aisa rishta tha jo aaj sochna bhi mushkil hai — aur iska asar aaj bhi India ki foreign policy par padta hai"

The adaptation reframes the hook, adjusts cultural references, ties the topic to the local audience's interests, and uses idioms/phrasing natural to that language.

**Target Languages (in priority order):**

| Language | Code | Why | Audience Size | YouTube CPM | Competition |
|----------|------|-----|---------------|-------------|-------------|
| Hindi | `hi` | Massive underserved market, huge YouTube adoption in India | 600M+ speakers | $1-3 | Low for quality content |
| Urdu | `ur` | Pakistan market, geopolitics very popular, overlaps with Hindi audience | 230M+ speakers | $1-2 | Very low |
| Spanish | `es` | Global reach (20+ countries), growing explainer niche | 600M+ speakers | $3-8 | Medium |
| Arabic | `ar` | High CPM in Gulf countries, underserved documentary space | 400M+ speakers | $5-15 | Low |

**How it works:**
1. Read the English `script.json`
2. Read the original `research.json` (the AI needs the raw research to reframe, not just the English script)
3. For each target language, send both to Claude with the language-specific localization prompt
4. The AI produces an adapted script with the same scene structure but culturally reframed narration
5. Save as `script_hi.json`, `script_ur.json`, etc.

**Localization System Prompt Template (save per-language in `prompts/localize_{code}.md`):**

```
You are a script adapter for a {LANGUAGE} YouTube documentary channel. You have been given:
1. Original research about a topic
2. An English script that was written for a Western/American audience

Your job is to ADAPT (not translate) this into a {LANGUAGE} script for a {REGION} audience.

ADAPTATION RULES:
- REFRAME THE HOOK: Make the opening personally relevant to {REGION} viewers. Why should THEY care?
- CULTURAL CONTEXT: Add context that {REGION} viewers need but Western viewers wouldn't. Remove context that's obvious to {REGION} viewers but was explained for Westerners.
- LOCAL CONNECTIONS: Tie the story to {REGION}'s history, politics, or current situation wherever natural. If the topic directly involves {REGION}, lean into that perspective.
- IDIOMS & TONE: Use natural {LANGUAGE} expressions, idioms, and phrasing. The script should sound like a native {LANGUAGE} speaker wrote it from scratch, not like a translation.
- NAMES & PLACES: Use locally familiar transliterations and naming conventions.
- SENSITIVITY: Be aware of political/religious sensitivities specific to {REGION}. Avoid framing that would alienate the audience.
- KEEP THE STRUCTURE: Maintain the same scene-by-scene structure and approximate timing so the same visuals can be reused.

SCRIPT MUST BE WRITTEN ENTIRELY IN {LANGUAGE} SCRIPT (e.g., Devanagari for Hindi, Nastaliq for Urdu, Arabic script for Arabic).

The visual_search_queries should remain in English (since image search APIs work best in English).
The visual_description should remain in English (for the pipeline to process).
The on_screen_text MUST be translated to {LANGUAGE}.

Return the same JSON scene format as the English script.
```

**Per-Language Prompt Specifics:**

**Hindi (`prompts/localize_hi.md`):**
- Write in Devanagari script
- Use conversational Hinglish where natural (mixing some English terms that Hindi speakers commonly use, like "government", "policy", "military")
- Reference India's geopolitical position, India's relationships with the countries involved
- Tone: slightly more dramatic/emotional than the English version — Hindi YouTube audiences respond well to passion
- For the Iran-US topic: emphasize India's oil dependency on Iran, Chabahar port, India caught between US sanctions and Iran relations

**Urdu (`prompts/localize_ur.md`):**
- Write in Nastaliq Urdu script
- Reference Pakistan's perspective and regional implications
- More formal/literary tone than Hindi — Urdu audiences appreciate eloquent language
- Use Urdu-specific vocabulary (avoid Hindi-leaning words where distinct Urdu alternatives exist)
- For the Iran-US topic: emphasize Pakistan's border with Iran, sectarian dimensions, Balochistan, how Pakistan navigates US-Iran tensions

**Spanish (`prompts/localize_es.md`):**
- Write in neutral Latin American Spanish (avoid Spain-specific expressions)
- Reference Latin America's geopolitical perspective where relevant
- Tone: engaging but slightly more formal than the English version
- Use "ustedes" not "vosotros"
- For the Iran-US topic: draw parallels to US interventionism in Latin America, connect to oil politics

**Arabic (`prompts/localize_ar.md`):**
- Write in Modern Standard Arabic (MSA) — understood across all Arabic-speaking countries
- Reference the Arab world's perspective and regional implications
- Be very careful with sectarian framing (Sunni/Shia) — keep it factual and neutral
- Tone: authoritative, documentary-style
- For the Iran-US topic: emphasize Gulf states' perspective, Iran's regional influence, Arab-Iranian dynamics

**Output format (`script_hi.json` example):**
```json
{
  "language": "hi",
  "language_name": "Hindi",
  "channel_name": "Your Hindi Channel Name",
  "title": "ईरान और अमेरिका कभी सबसे अच्छे दोस्त थे — फिर क्या हुआ? | भारत पर असर",
  "description": "Hindi YouTube description with Hindi keywords...",
  "tags": ["ईरान", "अमेरिका", "इतिहास", "भारत", "iran", "usa", "india"],
  "total_duration_estimate": "12:00",
  "thumbnail_text": "ईरान-अमेरिका दोस्ती ख़त्म!",
  "scenes": [
    {
      "scene_number": 1,
      "timestamp_start": "0:00",
      "timestamp_end": "0:28",
      "narration": "1953 का साल है। ईरान के शाह अमेरिकी राष्ट्रपति को एक तोहफा देने वाले हैं... और इस दोस्ती का असर आज भी भारत की foreign policy पर पड़ रहा है।",
      "visual_description": "Black and white photo of Shah meeting Eisenhower, slow zoom",
      "on_screen_text": "तेहरान, 1953",
      "visual_search_queries": ["Shah Iran Eisenhower 1953 meeting", "Tehran 1950s"],
      "mood": "nostalgic"
    }
  ]
}
```

**Implementation notes:**
- Claude is excellent at this task — it can adapt scripts culturally, not just translate
- Always send the original RESEARCH alongside the English script so the AI can pull in region-specific facts
- Run localization in parallel (all languages at once) to save time
- The visual_search_queries stay in English because Pexels/Wikimedia search works best in English
- Tags should include BOTH the local language AND English tags (helps discoverability)
- Title should be in the target language but can include 1-2 English words if that's natural for the audience
- Consider A/B testing: some Hindi channels use English titles with Hindi audio — test which gets more clicks

**Text Overlay Rendering (`utils/localizer.py`):**
Non-Latin scripts need special handling for on-screen text:
- Hindi: Devanagari — use Noto Sans Devanagari font, renders left-to-right
- Urdu: Nastaliq — use Noto Nastaliq Urdu font, renders RIGHT-TO-LEFT
- Arabic: use Noto Sans Arabic font, renders RIGHT-TO-LEFT
- Spanish: standard Latin — use Noto Sans, left-to-right
- For RTL languages (Urdu, Arabic), the text rendering in MoviePy/Pillow needs the `arabic_reshaper` and `python-bidi` packages to correctly join and display characters
- Download Noto fonts from Google Fonts (free) — place in `fonts/` directory

---

### Stage 4: Asset Collection (`stage_assets.py`)

**Purpose:** For each scene in the script, find or generate appropriate images/video clips.

**Image/Video Sources (in priority order):**
1. **Pexels API** (free, no API key needed for low volume) — stock photos and videos
2. **Pixabay API** (free) — stock photos, illustrations, vectors
3. **Wikimedia Commons API** (free) — BEST for historical content, public domain
4. **Unsplash API** (free tier) — high quality photos
5. **Archive.org** — historical footage, public domain
6. **AI Image Generation (optional):**
   - Flux (via Replicate API) — ~$0.003 per image
   - DALL-E 3 (via OpenAI API) — ~$0.04 per image
   - Stable Diffusion (self-hosted, free) — requires GPU

**How it works:**
1. Read `script.json`
2. For each scene, use the `visual_search_queries` to search image APIs
3. Download the best-matching images/clips to `assets/scene_01/`, `assets/scene_02/`, etc.
4. Generate a manifest file mapping scenes to their downloaded assets
5. For scenes where stock footage isn't suitable, optionally generate AI images

**Output: `assets/` directory + `assets/manifest.json`:**
```json
{
  "scenes": [
    {
      "scene_number": 1,
      "assets": [
        {"file": "assets/scene_01/img_001.jpg", "source": "wikimedia", "query": "Shah Eisenhower 1953", "license": "public_domain"},
        {"file": "assets/scene_01/img_002.jpg", "source": "pexels", "query": "Tehran 1950s", "license": "pexels_license"}
      ]
    }
  ]
}
```

**Implementation notes:**
- Pexels API: `pip install pexels-api` or just use `requests` — endpoint is `https://api.pexels.com/v1/search`
- Wikimedia API: REST endpoint `https://commons.wikimedia.org/w/api.php` — search with `action=query&generator=search`
- Download multiple images per scene (3-5) so the video builder can use Ken Burns zoom/pan across them
- Respect rate limits — add small delays between API calls
- Track licenses in the manifest for legal safety
- For historical content, Wikimedia is your goldmine — prioritize it

---

### Stage 5: Audio Generation (`stage_audio.py`)

**Purpose:** Convert the script narration into natural-sounding voiceover audio.

**TTS Options:**
1. **Edge TTS (free, primary choice):**
   - Microsoft's TTS via the `edge-tts` Python package
   - `pip install edge-tts`
   - Very natural voices, completely free, no API key
   - Supports SSML for controlling pace, pauses, emphasis

2. **ElevenLabs (paid, premium option):**
   - Much more natural and expressive
   - Free tier: ~10,000 characters/month
   - Paid: starts at $5/month
   - Can clone voices
   - Supports Hindi, Arabic, Spanish and many other languages
   - Use when you want higher quality for proven content

3. **Coqui TTS (free, self-hosted):**
   - Open source, runs locally
   - Quality is decent but below Edge TTS
   - Good for unlimited generation with no API limits

**Multi-Language Voice Configuration (Edge TTS):**

| Language | Voice Name | Style | Notes |
|----------|-----------|-------|-------|
| English | `en-US-GuyNeural` | Deep, documentary | Primary English voice |
| English (alt) | `en-US-AndrewNeural` | Warm, engaging | Good for lighter topics |
| Hindi | `hi-IN-MadhurNeural` | Male, clear | Best Hindi male voice for narration |
| Hindi (alt) | `hi-IN-SwaraNeural` | Female, expressive | Good female alternative |
| Urdu | `ur-PK-AsadNeural` | Male, authoritative | Best Urdu male voice available |
| Urdu (alt) | `ur-PK-UzmaNeural` | Female | Female alternative |
| Spanish | `es-MX-JorgeNeural` | Male, neutral LatAm | Best for pan-Latin American audience |
| Spanish (alt) | `es-MX-DaliaNeural` | Female, warm | Female alternative |
| Arabic | `ar-SA-HamedNeural` | Male, formal | Saudi MSA accent, widely understood |
| Arabic (alt) | `ar-EG-ShakirNeural` | Male, Egyptian | Egyptian accent, very popular across Arab world |

**How to list all available Edge TTS voices:**
```bash
edge-tts --list-voices | grep -E "hi-IN|ur-PK|es-MX|es-ES|ar-SA|ar-EG|en-US"
```

**How it works (updated for multi-language):**
1. Read the script file for the target language (`script.json` for English, `script_hi.json` for Hindi, etc.)
2. Select the appropriate voice from the language config
3. For each scene, extract the narration text
4. Generate audio for each scene separately (so timing is controllable)
5. Also generate one combined full narration audio file
6. Save to language-specific subdirectory: `audio/en/`, `audio/hi/`, etc.
7. Repeat for each target language

**Output (per language):**
```
audio/
├── en/
│   ├── scene_01.mp3
│   ├── scene_02.mp3
│   ├── full_narration.mp3
│   └── audio_manifest.json
├── hi/
│   ├── scene_01.mp3
│   ├── scene_02.mp3
│   ├── full_narration.mp3
│   └── audio_manifest.json
├── ur/
│   └── ... (same structure)
├── es/
│   └── ...
└── ar/
    └── ...
```

**`audio/hi/audio_manifest.json` example:**
```json
{
  "language": "hi",
  "voice": "hi-IN-MadhurNeural",
  "segments": [
    {"scene": 1, "file": "audio/hi/scene_01.mp3", "duration_seconds": 31.2},
    {"scene": 2, "file": "audio/hi/scene_02.mp3", "duration_seconds": 48.7}
  ],
  "total_duration_seconds": 745.0
}
```

**IMPORTANT: Duration will vary by language.** The same content takes different amounts of time to speak in different languages. Hindi and Urdu narration typically runs 10-20% longer than English. Spanish is roughly the same. Arabic can be 5-15% longer. The video assembly stage MUST use each language's actual audio duration, not the English timing.

**Implementation notes:**
- Edge TTS async example: `edge-tts --voice en-US-GuyNeural --text "Your text" --write-media output.mp3`
- In Python: use `edge_tts.Communicate()` for programmatic control
- Add ~0.5 second silence between scenes for natural pacing
- Consider generating word-level timestamps (Edge TTS supports this) for precise subtitle alignment
- Store the voice selection in `config.yaml` so it's consistent across all videos

---

### Stage 6: Video Assembly (`stage_video.py`)

**Purpose:** Combine images, audio, and text overlays into a finished video.

**Tools:**
- **MoviePy** (`pip install moviepy`) — Python library for video editing, wraps FFmpeg
- **FFmpeg** — must be installed on the system (`sudo apt install ffmpeg` or `brew install ffmpeg`)
- **Pillow** — for image processing/resizing before assembly

**Video Assembly Logic:**
1. Read `script.json`, `assets/manifest.json`, and `audio/audio_manifest.json`
2. For each scene:
   - Load the scene's images
   - Apply Ken Burns effect (slow zoom/pan) to make static images feel dynamic
   - Duration = the audio segment duration for that scene
   - Add on-screen text overlays if specified in the script
   - Add subtle transitions between scenes (crossfade, fade to black)
3. Concatenate all scenes
4. Mix in the full narration audio track
5. Optionally add background music (low volume, royalty-free)
6. Add subtitles/captions (critical for engagement)
7. Export as MP4 (1920x1080 for YouTube, 1080x1920 for Shorts/Reels/TikTok)

**Ken Burns Effect Implementation:**
```python
# Pseudocode for Ken Burns on a static image
# Crop a region of the image and slowly pan/zoom over the scene duration
# Start with a wider crop, end with a tighter crop (zoom in)
# Or start zoomed in on a face/detail, pull out to reveal context
# MoviePy can do this with resize + crop + position animations
```

**Key visual techniques to implement:**
- Ken Burns zoom/pan on static images (MOST IMPORTANT — this is what makes image-based videos feel professional)
- Crossfade transitions between scenes (0.5-1 second)
- Lower-third text overlays for dates, names, locations
- Full-screen text for dramatic emphasis quotes
- Subtle vignette/color grading for mood (dark for tense scenes, warm for nostalgic)
- Animated progress bar or chapter markers (optional but nice)

**Output (per language):**
```
projects/iran-us-history/
├── output_en_youtube.mp4       # English 1920x1080
├── output_en_short_01.mp4      # English short
├── output_hi_youtube.mp4       # Hindi 1920x1080
├── output_hi_short_01.mp4      # Hindi short
├── output_ur_youtube.mp4       # Urdu 1920x1080
├── output_ur_short_01.mp4      # Urdu short
├── output_es_youtube.mp4       # Spanish 1920x1080
├── output_es_short_01.mp4      # Spanish short
├── output_ar_youtube.mp4       # Arabic 1920x1080
├── output_ar_short_01.mp4      # Arabic short
├── thumbnail_en.jpg
├── thumbnail_hi.jpg
├── thumbnail_ur.jpg
├── thumbnail_es.jpg
└── thumbnail_ar.jpg
```

**Multi-language video assembly notes:**
- The base visuals (images, Ken Burns, transitions) are SHARED across all languages — render them once
- What changes per language: the audio track, the on-screen text overlays, and the subtitle file
- Build the visual base layer first, then composite language-specific audio + text on top
- This means producing 5 language versions is NOT 5x the rendering work — more like 1.5x
- For RTL languages (Urdu, Arabic): text overlays need right-alignment and RTL shaping via `arabic_reshaper` + `python-bidi`
- Thumbnails need localized text — generate per language using Pillow with the correct font

**Implementation notes:**
- MoviePy is easier to code with but slower to render. For production scale, consider FFmpeg commands directly.
- Resolution: always work in 1080p (1920x1080) — YouTube compresses anyway
- FPS: 24fps is fine for this content style
- Export settings: H.264 codec, AAC audio, ~8-12 Mbps bitrate
- Subtitles: can burn in (harder) or export as SRT file (YouTube accepts uploads)
- Background music: use royalty-free sources like Pixabay Music, Uppbeat (free tier), or YouTube Audio Library
- For Shorts/Reels/TikTok: automatically extract the most dramatic 60-second segment from the script

---

### Stage 7: Publishing (`stage_publish.py`)

**Purpose:** Upload finished videos to YouTube, and optionally TikTok.

**YouTube Upload:**
- Use **YouTube Data API v3** with OAuth2
- `pip install google-api-python-client google-auth-oauthlib`
- Can set: title, description, tags, thumbnail, category, privacy status, schedule publish time
- Upload the video file + metadata from `script.json`

**TikTok Upload:**
- TikTok's API for uploads is more restrictive
- Consider using browser automation (Playwright/Selenium) as a fallback
- Or manually upload Shorts from the output folder

**Short-form repurposing:**
- Automatically extract 2-3 sixty-second clips from the full video
- Criteria for clip selection: scenes with highest dramatic potential (from the mood field)
- Add a hook text overlay at the start: "You won't believe what the CIA did in 1953..."
- Add a CTA at the end: "Full video on our channel"

**Implementation notes:**
- YouTube API has a daily upload quota — plan around this
- Schedule uploads for optimal times (generally 2-5 PM EST for US audiences)
- A/B test thumbnails if YouTube Studio supports it for your account
- Consider posting Shorts 1-2 days after the long-form to drive traffic back

---

## Config File (`config.yaml`)

```yaml
# API Keys
api_keys:
  anthropic: "sk-ant-..."          # Claude API
  openai: "sk-..."                 # GPT API (optional)
  google_ai: "..."                 # Gemini API (optional)
  pexels: "..."                    # Pexels image search
  elevenlabs: "..."                # ElevenLabs TTS (optional)

# Default AI Models per Stage
models:
  research: "claude-sonnet-4-20250514"       # Best for synthesis
  script: "claude-sonnet-4-20250514"         # Best for narrative writing
  localization: "claude-sonnet-4-20250514"   # Best for cultural adaptation
  scene_breakdown: "claude-sonnet-4-20250514"

# ============================================================
# MULTI-LANGUAGE & MULTI-CHANNEL CONFIGURATION
# ============================================================
# Each language gets its own YouTube channel.
# The pipeline produces one video per language from a single topic.

languages:
  en:
    enabled: true
    name: "English"
    channel_name: "Your English Channel Name"
    youtube_oauth: "credentials/youtube_en.json"
    voice: "en-US-GuyNeural"
    voice_alt: "en-US-AndrewNeural"
    font: "fonts/NotoSans.ttf"
    text_direction: "ltr"
    channel_voice_description: "Knowledgeable but casual. Like a smart friend at a bar explaining geopolitics. Uses humor sparingly. Never condescending."
    upload_time: "14:00"         # 2 PM EST — peak US viewing
    youtube_category: "27"       # Education
    tags_language: "en"

  hi:
    enabled: true
    name: "Hindi"
    channel_name: "Your Hindi Channel Name"
    youtube_oauth: "credentials/youtube_hi.json"
    voice: "hi-IN-MadhurNeural"
    voice_alt: "hi-IN-SwaraNeural"
    font: "fonts/NotoSansDevanagari.ttf"
    text_direction: "ltr"
    channel_voice_description: "Engaging and slightly dramatic. Uses Hinglish naturally (mixing English terms like 'government', 'policy' where Hindi speakers would). Speaks to an Indian audience — references India's perspective."
    upload_time: "18:00"         # 6 PM IST — peak India viewing
    youtube_category: "27"
    tags_language: "hi"
    localization_notes: "Reframe around India's perspective. Reference India's relationships with the countries involved. Use Hinglish naturally."

  ur:
    enabled: true
    name: "Urdu"
    channel_name: "Your Urdu Channel Name"
    youtube_oauth: "credentials/youtube_ur.json"
    voice: "ur-PK-AsadNeural"
    voice_alt: "ur-PK-UzmaNeural"
    font: "fonts/NotoNastaliqUrdu.ttf"
    text_direction: "rtl"        # RIGHT TO LEFT
    channel_voice_description: "Eloquent and slightly literary. More formal than Hindi. Uses pure Urdu vocabulary. Speaks to a Pakistani audience."
    upload_time: "19:00"         # 7 PM PKT — peak Pakistan viewing
    youtube_category: "27"
    tags_language: "ur"
    localization_notes: "Reframe around Pakistan's perspective. Use Urdu-specific vocabulary (not Hindi-leaning). Respect political sensitivities."
    rtl_packages: ["arabic_reshaper", "python-bidi"]  # Required for text rendering

  es:
    enabled: true
    name: "Spanish"
    channel_name: "Your Spanish Channel Name"
    youtube_oauth: "credentials/youtube_es.json"
    voice: "es-MX-JorgeNeural"
    voice_alt: "es-MX-DaliaNeural"
    font: "fonts/NotoSans.ttf"
    text_direction: "ltr"
    channel_voice_description: "Engaging neutral Latin American Spanish. Uses 'ustedes' not 'vosotros'. Avoids Spain-specific slang."
    upload_time: "17:00"         # 5 PM across LatAm timezones
    youtube_category: "27"
    tags_language: "es"
    localization_notes: "Use neutral Latin American Spanish. Draw parallels to Latin American history/politics where relevant."

  ar:
    enabled: true
    name: "Arabic"
    channel_name: "Your Arabic Channel Name"
    youtube_oauth: "credentials/youtube_ar.json"
    voice: "ar-SA-HamedNeural"
    voice_alt: "ar-EG-ShakirNeural"
    font: "fonts/NotoSansArabic.ttf"
    text_direction: "rtl"        # RIGHT TO LEFT
    channel_voice_description: "Authoritative and measured. Modern Standard Arabic for pan-Arab reach. Documentary tone."
    upload_time: "20:00"         # 8 PM Gulf time — peak Arab viewing
    youtube_category: "27"
    tags_language: "ar"
    localization_notes: "Use Modern Standard Arabic. Frame from Arab world perspective. Be careful with sectarian topics — keep neutral and factual."
    rtl_packages: ["arabic_reshaper", "python-bidi"]

# Content Niches (for topic discovery scoring)
niches:
  - "geopolitics"
  - "dark history"
  - "economics"
  - "alternate history"

# Video Output
video:
  resolution: [1920, 1080]
  fps: 24
  text_color: "#FFFFFF"
  bg_music_volume: 0.08             # Very low background music
  transition_duration: 0.8          # Seconds for crossfades
  ken_burns_zoom_range: [1.0, 1.2]  # 20% zoom over scene duration
  shorts_resolution: [1080, 1920]   # Vertical for Shorts/Reels/TikTok
  shorts_duration_max: 60           # Seconds

# Publishing
publishing:
  default_privacy: "private"        # Start private, review, then publish
  schedule_offset_hours: 24         # Schedule 24h in the future
  shorts_delay_days: 2              # Post shorts 2 days after long-form
```

---

## Unified AI Client (`utils/ai_client.py`)

This is a wrapper that lets you call any AI model with the same interface:

```python
# Usage:
# from utils.ai_client import call_ai
# result = call_ai(
#     model="claude-sonnet-4-20250514",   # or "gpt-4o", "gemini-2.0-flash"
#     system_prompt="You are a researcher...",
#     user_prompt="Research the history of Iran-US relations",
#     response_format="json"              # optional: request JSON response
# )

# The wrapper should:
# 1. Detect which provider from the model name
# 2. Use the appropriate SDK (anthropic / openai / google-generativeai)
# 3. Handle retries and rate limits
# 4. Parse JSON responses if requested
# 5. Return a unified response object
```

---

## Getting Started — Build Order

Build the pipeline in this order. Each phase is independently useful.

### Phase 1: Core Infrastructure (do this first)
1. Set up the project directory structure
2. Create `config.yaml` with API keys
3. Build `utils/ai_client.py` — the unified AI wrapper
4. Build `pipeline/runner.py` — the orchestrator that can run individual stages or the full chain, with `--lang` flag support

### Phase 2: English Content Generation (the brain)
5. Build `stage_topic.py` — start simple: manual topic entry + Google Trends lookup
6. Build `stage_research.py` — Claude API call with the research system prompt
7. Build `stage_script.py` — Claude API call with the script system prompt
8. **TEST HERE:** Generate English scripts and manually review quality. Iterate on the system prompts until scripts are consistently good.

### Phase 3: Localization (the multiplier)
9. Build `stage_localize.py` — takes English script + research, produces localized scripts per language
10. Create per-language localization prompts in `prompts/localize_{code}.md`
11. **TEST HERE:** Generate Hindi and Urdu scripts. Have native speakers review (or review yourself). The scripts should feel like they were written natively, not translated. Iterate on localization prompts.

### Phase 4: Media Production (the body)
12. Build `stage_assets.py` — Pexels + Wikimedia image search and download (shared across languages)
13. Build `stage_audio.py` — Edge TTS generation with multi-language voice support
14. Build `utils/localizer.py` — font loading, RTL text shaping, localized text overlay rendering
15. Build `stage_video.py` — MoviePy assembly with Ken Burns effects, per-language audio + text compositing
16. **TEST HERE:** Generate complete videos in English + one other language. Manually review. Tune visual timing, transitions, text overlays. Verify RTL text renders correctly for Urdu/Arabic.

### Phase 5: Distribution
17. Build `stage_publish.py` — YouTube upload with multi-channel support (one channel per language)
18. Add short-form clip extraction for Reels/TikTok per language
19. Add thumbnail generation with localized text per language

### Phase 6: Automation & Scale
20. Add a scheduler (cron or APScheduler) to run the full pipeline daily
21. Add topic scoring to auto-select the best trending topic
22. Add analytics tracking (YouTube API) per channel to learn which topics perform best in which languages
23. Feed performance data back into topic selection for a self-improving loop
24. Add cross-promotion: auto-generate community posts on each channel promoting the other language channels

---

## Dependencies (`requirements.txt`)

```
# AI Clients
anthropic>=0.40.0
openai>=1.50.0
google-generativeai>=0.8.0

# Topic Discovery
pytrends>=4.9.0
# newsapi-python  # optional

# Image/Asset Search
requests>=2.31.0
Pillow>=10.0.0

# Text to Speech
edge-tts>=6.1.0
# elevenlabs  # optional, for premium TTS

# Video Assembly
moviepy>=1.0.3

# RTL Language Support (required for Urdu, Arabic text overlays)
arabic-reshaper>=3.0.0
python-bidi>=0.4.2

# YouTube Publishing
google-api-python-client>=2.100.0
google-auth-oauthlib>=1.1.0

# Config
pyyaml>=6.0.1

# Utilities
python-dotenv>=1.0.0
```

---

## CLI Usage (target interface)

```bash
# Run the full pipeline for a topic (English only)
python -m pipeline.runner --topic "Iran US history" --run all --lang en

# Run the full pipeline for ALL languages
python -m pipeline.runner --topic "Iran US history" --run all --lang all

# Run just one stage
python -m pipeline.runner --project iran-us-history --run research
python -m pipeline.runner --project iran-us-history --run script
python -m pipeline.runner --project iran-us-history --run localize --lang all     # Localize to all enabled languages
python -m pipeline.runner --project iran-us-history --run localize --lang hi,ur   # Localize to specific languages
python -m pipeline.runner --project iran-us-history --run assets
python -m pipeline.runner --project iran-us-history --run audio --lang all
python -m pipeline.runner --project iran-us-history --run video --lang all
python -m pipeline.runner --project iran-us-history --run publish --lang all

# Discover trending topics
python -m pipeline.runner --run discover --niche geopolitics

# Re-run a stage after manual edits
python -m pipeline.runner --project iran-us-history --run video --lang hi --force

# Run the full pipeline for English, then localize and produce all languages
python -m pipeline.runner --topic "Iran US history" --run all --lang en
# (manually review English script.json, make edits if needed)
python -m pipeline.runner --project iran-us-history --run localize,audio,video,publish --lang hi,ur,es,ar
```

---

## Content Strategy Notes

### Best Performing Niches for AI-Generated Faceless Content
1. **"How did we get here" geopolitical explainers** — ride news cycles, evergreen after
2. **Dark history / untold stories** — CIA ops, Cold War, forgotten events
3. **Money/economics tied to current events** — high CPM ($15-30)
4. **"What if" alternate history** — highly shareable, creative freedom with AI images

### Multi-Language Strategy (The Revenue Multiplier)

This is the core business model. One topic → one research pass → one English script → 4 localized adaptations → 5 videos across 5 channels from essentially one unit of creative work.

**Revenue math (conservative, at 6 months):**
- English channel: 3 videos/week × 5,000 avg views × $7 CPM = ~$105/week
- Hindi channel: 3 videos/week × 8,000 avg views × $1.5 CPM = ~$36/week
- Urdu channel: 3 videos/week × 4,000 avg views × $1.5 CPM = ~$18/week
- Spanish channel: 3 videos/week × 5,000 avg views × $5 CPM = ~$75/week
- Arabic channel: 3 videos/week × 3,000 avg views × $10 CPM = ~$90/week
- **Total: ~$324/week = ~$1,300/month**

These are conservative estimates. Hindi/Urdu view counts can be much higher due to lower competition. Arabic CPM in Gulf countries can reach $15-20.

**Key insight:** Hindi has low CPM but massive potential volume. Arabic has high CPM but smaller audiences. Spanish is the best balance. English is the most competitive. Running all four hedges your bets.

**What to localize first:**
1. Start with English + Hindi (biggest underserved opportunity)
2. Add Urdu once Hindi pipeline is smooth (very similar workflow, mostly language/font changes)
3. Add Spanish (different audience entirely, good diversification)
4. Add Arabic last (RTL rendering adds complexity, save it for when the pipeline is stable)

### Platform Strategy
- **YouTube (long-form)** = PRIMARY revenue source. Ad CPM is $1-30 depending on niche and language.
- **YouTube Shorts / TikTok / Reels** = FREE marketing funnel to drive YouTube subs. Don't count on monetization here.
- Repurpose every long-form video into 2-3 short clips highlighting the most dramatic moments.
- **Separate YouTube channel per language** — this is critical. Mixed-language channels confuse the algorithm.
- Cross-promote between channels: "Watch this in Hindi on our Hindi channel" in community posts.

### Monetization Requirements
- YouTube: 1,000 subscribers + 4,000 watch hours (or 10M Shorts views) to monetize
- Strategy: Publish consistently (3-5 videos/week per channel using this pipeline), focus on searchable topics with sustained interest
- With 5 channels publishing 3 videos/week each, that's 15 videos/week — the pipeline makes this feasible

### Key Quality Tips
- The SCRIPT is everything. Spend 80% of optimization time on the script system prompt.
- The LOCALIZATION is the second most important. Bad translation = dead channel. Good adaptation = channel that feels native.
- Pacing: something interesting must happen every 30 seconds or viewers drop off.
- Thumbnails: high contrast, 3 words max, face or dramatic image. Localize thumbnail text per language.
- First 30 seconds determine if people stay. The hook must be irresistible — and culturally relevant to each audience.
- Subtitles/captions boost retention by 15-25%. Always include them. For Hindi content, include English subtitles too (many Hindi speakers read English).
- Track which topics perform differently across languages — a topic that flops in English might explode in Hindi or Arabic. Use this data to inform future topic selection per channel.
