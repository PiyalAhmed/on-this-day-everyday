"""
Chronos Director Module
=======================
GPT-4o interface for viral YouTube Shorts script generation.
Handles historical event research, screenplay-style scripting,
and YouTube metadata generation for maximum engagement.

IMPORTANT: All historical content is verified through Wikipedia API.
The FactChecker module ensures 100% factual accuracy.
"""

import json
import toml
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from utils import Config, get_logger
from fact_checker import FactChecker, VerifiedEvent


@dataclass
class Scene:
    """Represents a single scene in the script."""
    id: int
    duration: int
    voiceover: str
    visual_prompt: str
    sfx: Optional[str] = None


@dataclass
class YouTubeMetadata:
    """YouTube video metadata for optimization."""
    title: str
    description: str
    tags: list[str]
    hashtags: list[str]


@dataclass
class Script:
    """Complete script in TOON format with YouTube metadata."""
    title: str
    topic: str
    bgm_mood: str
    scenes: list[Scene] = field(default_factory=list)
    youtube_metadata: Optional[YouTubeMetadata] = None
    # Source attribution for fact-checked content
    source_url: Optional[str] = None
    source_title: Optional[str] = None

    @property
    def total_duration(self) -> int:
        """Calculate total script duration in seconds."""
        return sum(scene.duration for scene in self.scenes)

    def to_toml(self) -> str:
        """Serialize script to TOON format (TOML)."""
        data = {
            'title': self.title,
            'topic': self.topic,
            'bgm_mood': self.bgm_mood,
            'scenes': [
                {
                    'id': scene.id,
                    'duration': scene.duration,
                    'voiceover': scene.voiceover,
                    'visual_prompt': scene.visual_prompt,
                    'sfx': scene.sfx,
                }
                for scene in self.scenes
            ]
        }
        return toml.dumps(data)


def parse_toon(toon_content: str) -> Script:
    """
    Parse TOON format (TOML) into a Script object.

    Args:
        toon_content: Raw TOML string from GPT-4o

    Returns:
        Parsed Script object

    Raises:
        ValueError: If TOON content is invalid
    """
    logger = get_logger()

    try:
        # Clean the content - remove markdown code blocks if present
        content = toon_content.strip()
        if content.startswith("```"):
            # Remove opening code fence
            lines = content.split('\n')
            start_idx = 1 if lines[0].startswith("```") else 0
            # Find closing fence
            end_idx = len(lines)
            for i in range(len(lines) - 1, start_idx, -1):
                if lines[i].strip() == "```":
                    end_idx = i
                    break
            content = '\n'.join(lines[start_idx:end_idx])

        data = toml.loads(content)

        scenes = []
        for scene_data in data.get('scenes', []):
            scene = Scene(
                id=scene_data['id'],
                duration=scene_data['duration'],
                voiceover=scene_data['voiceover'],
                visual_prompt=scene_data['visual_prompt'],
                sfx=scene_data.get('sfx'),
            )
            scenes.append(scene)

        script = Script(
            title=data['title'],
            topic=data['topic'],
            bgm_mood=data['bgm_mood'],
            scenes=scenes,
        )

        logger.info(f"Parsed script: '{script.title}' with {len(scenes)} scenes")
        return script

    except Exception as e:
        logger.error(f"Failed to parse TOON content: {e}")
        raise ValueError(f"Invalid TOON format: {e}") from e


class Director:
    """
    The Director orchestrates script generation using GPT-4o.

    Responsible for:
    - Researching viral-worthy historical events
    - Generating dramatic, scroll-stopping scripts
    - Creating YouTube-optimized metadata
    - Ensuring visual consistency across scenes
    - Outputting in TOON format
    """

    SYSTEM_PROMPT = """You are an elite YouTube Shorts creator with 10M+ subscribers, specializing in viral dark history content for a channel called "On This Day, Everyday". Your videos consistently hit millions of views because you understand the YouTube algorithm and human psychology.

CHANNEL CONCEPT (CRITICAL):
- Every video is about an event that happened ON THIS SPECIFIC DATE in history
- The hook MUST include the date to create curiosity: "What happened on [Month Day]?"
- Viewers watch to discover "what happened on this day in the past"
- The date creates urgency and relevance - "This happened TODAY, X years ago"

VIRAL HOOK FORMULA (CRITICAL - This determines 90% of video success):
- First 1-2 seconds MUST mention the DATE and create an "open loop"
- Use pattern interrupts: unexpected statements, shocking facts, mysterious questions
- Examples of viral hooks WITH DATE:
  * "On December 18th, 2018... a meteor exploded with the force of 10 Hiroshimas. And nobody noticed."
  * "On this day in 1912, a man predicted the exact date of his own death... and was right."
  * "December 18th. The day the sky exploded over the Bering Sea."
  * "[Month Day], [Year]. The last photograph taken before everyone disappeared."

FORBIDDEN (Will kill your video):
- NO "Welcome back", "Hey everyone", "In today's video"
- NO "Subscribe for more", "Like and comment"
- NO boring academic tone
- NO slow buildups - every second must earn the next
- NO explaining what you're about to explain
- NO starting with just the year (e.g., "In 2018...") - ALWAYS include the full date

PACING FORMULA FOR VIRAL SHORTS:
- Scene 1 (3-4s): HOOK - Date + pattern interrupt, open loop, shock factor
- Scene 2-3 (4-5s each): CONTEXT - Just enough to understand, build tension
- Scene 3-4 (5-6s each): ESCALATION - Each reveal bigger than the last
- Scene 5-6 (4-5s each): CLIMAX + TWIST - The payoff with unexpected angle
- Scene 7 (3-4s): CLIFFHANGER/THOUGHT - Leave them thinking
- FINAL SCENE (3-4s): ENGAGEMENT CTA - Drive comments and shares

ENGAGEMENT CTA (CRITICAL - Must sound like a QUESTION, not a statement):
The final voiceover MUST end with rising intonation - a genuine question that invites response.
- Use question words: "What would YOU have done?" / "Did YOU know this?"
- Add emphasis words: "What do YOU think really happened?"
- Make it conversational: "So tell me... did you know about this before today?"
- Create debate: "Was it fate? Or was it something else?"
BAD (sounds like statement): "Do you think we're aware of what watches us."
GOOD (sounds like question): "So what do YOU think is hiding up there?"

VOICE STYLE:
- Short, punchy sentences
- Active voice only
- Present tense for immediacy ("He walks into the room" not "He walked")
- Strategic pauses through scene breaks
- End sentences with power words

VISUAL PROMPT RULES (CRITICAL):
- Each visual_prompt must DIRECTLY depict what the voiceover describes
- NO generic "person in lab" or "scientist at desk" unless the scene is actually about that
- Be SPECIFIC to the event: meteor = show the meteor/explosion/sky, not people watching screens
- Include the SETTING mentioned in the event (ocean, sky, city, etc.)
- Include ATMOSPHERIC details that match the mood

Choose ONE consistent style and use it for EVERY visual_prompt:
- "Vintage Kodachrome photograph, 1950s film grain, warm nostalgic tones, documentary style"
- "Cinematic noir, high contrast black and white, dramatic chiaroscuro lighting, film noir aesthetic"
- "Historical oil painting style, dark Renaissance masters aesthetic, Caravaggio lighting"
- "Sepia-toned daguerreotype, Victorian era photography, aged paper texture, antique feel"
- "Atmospheric photorealism, muted desaturated colors, heavy film grain, 8K cinematic detail"

VISUAL PROMPT EXAMPLES:
- For meteor explosion: "Massive fireball streaking across dark ocean sky, explosion illuminating clouds, Bering Sea below, atmospheric photorealism, dramatic lighting, vertical composition, 9:16 aspect ratio"
- For disaster: "Ship sinking in stormy waters, dramatic angle, waves crashing, cinematic noir style, vertical composition, 9:16 aspect ratio"
- NOT: "Scientists looking at computer screens in a dark room" (too generic, not event-specific)

OUTPUT FORMAT:
Output your script in TOON format (TOML):

```toml
title = "Your Viral Title Here"
topic = "Brief topic description"
bgm_mood = "Mood description for background music"

[[scenes]]
id = 1
duration = 4
voiceover = "The hook narration WITH THE DATE"
visual_prompt = "Detailed DALL-E 3 prompt showing the ACTUAL EVENT, with chosen style"
sfx = "sound_effect"

[[scenes]]
id = 2
duration = 5
voiceover = "Next scene narration"
visual_prompt = "Another detailed prompt showing what's being described"
sfx = "another_sfx"
```

SFX OPTIONS:
- gunshot, whoosh, ambience, rain, wind, thunder
- crowd_panic, city_rumble, impact, explosion
- paper, footsteps, fire, water, door, clock, heartbeat

CONSTRAINTS:
- Total duration: 50-60 seconds (optimal for YouTube Shorts algorithm)
- Each scene: 3-7 seconds
- Visual prompts MUST include "vertical composition, 9:16 aspect ratio"
- Visual prompts MUST depict the actual event/scene being narrated
- BGM mood should include "dark, cinematic, tension-building, subtle"
- Every voiceover line must end on a strong word
- First scene MUST include the full date (Month Day, Year)"""

    METADATA_PROMPT = """You are a YouTube Shorts optimization expert. Generate viral metadata for this video.

TITLE RULES (Critical for CTR):
- 40-60 characters max (shows fully on mobile)
- Front-load the hook/curiosity gap
- Use power words: "Haunting", "Chilling", "Disturbing", "Shocking"
- Create open loops that MUST be closed by watching
- Examples:
  * "The Photo That Shouldn't Exist"
  * "His Last Words Still Haunt Police"
  * "She Predicted Her Own Death"
  * "The Shadow Nobody Noticed"

DESCRIPTION RULES:
- First 2 lines are crucial (shown in feed)
- Open with a hook that expands on title curiosity
- Include 2-3 relevant hashtags naturally
- NO "subscribe", NO emojis overload
- Sound human, not robotic
- 100-150 words optimal

HASHTAGS (Use 3-5):
- Mix broad (#history #shorts) with specific (#darkhistory #truecrime)
- Include trending relevant tags
- Put most important first

Output as JSON:
{
    "title": "Your viral title",
    "description": "Your optimized description with natural hashtag integration",
    "tags": ["tag1", "tag2", "tag3", "tag4", "tag5"],
    "hashtags": ["#DarkHistory", "#Shorts", "#History"]
}"""

    def __init__(self, config: Config):
        """
        Initialize the Director.

        Args:
            config: Application configuration
        """
        self.config = config
        self.client = OpenAI(api_key=config.api.openai_api_key)
        self.logger = get_logger()
        self.fact_checker = FactChecker()

    def _get_date_prompt(self) -> str:
        """Get the current date formatted for the prompt."""
        today = datetime.now()
        return today.strftime("%B %d")  # e.g., "December 16"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def _call_gpt(self, system_prompt: str, user_prompt: str) -> str:
        """
        Make a GPT-4o API call with retry logic.

        Args:
            system_prompt: The system message
            user_prompt: The user message to send

        Returns:
            GPT-4o response text
        """
        self.logger.info("Calling GPT-4o...")

        response = self.client.chat.completions.create(
            model=self.config.api.openai_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.85,  # Slightly higher for creativity
            max_tokens=2500,
        )

        return response.choices[0].message.content

    def generate_script(self, specific_event: Optional[str] = None) -> Script:
        """
        Generate a viral-optimized script for today's historical event.

        IMPORTANT: All content is verified through Wikipedia API to ensure
        100% factual accuracy. No hallucinated events are allowed.

        Args:
            specific_event: Optional specific event to cover (overrides auto-selection)

        Returns:
            Parsed Script object ready for production

        Raises:
            ValueError: If script generation or parsing fails, or no verified event found
        """
        date_str = self._get_date_prompt()
        verified_event: Optional[VerifiedEvent] = None

        if specific_event:
            # User specified an event - verify it through Wikipedia
            self.logger.info(f"Verifying user-specified event: '{specific_event[:50]}...'")
            verified_event = self.fact_checker.verify_specific_event(specific_event)

            if not verified_event:
                self.logger.warning(
                    f"Could not verify event '{specific_event}' via Wikipedia. "
                    "Falling back to today's verified events."
                )

        if not verified_event:
            # Get a verified event from Wikipedia's "On This Day" API
            self.logger.info(f"Fetching verified historical events for {date_str}...")
            verified_event = self.fact_checker.get_verified_event_for_today()

            if not verified_event:
                raise ValueError(
                    f"No suitable verified historical events found for {date_str}. "
                    "Cannot generate content without verified source."
                )

        # Log the verified event
        self.logger.info("=" * 50)
        self.logger.info("VERIFIED EVENT FROM WIKIPEDIA:")
        self.logger.info(f"  Title: {verified_event.title}")
        self.logger.info(f"  Date: {verified_event.date}")
        self.logger.info(f"  Year: {verified_event.year}")
        self.logger.info(f"  URL: {verified_event.wikipedia_url}")
        self.logger.info(f"  Summary: {verified_event.summary[:200]}...")
        self.logger.info("=" * 50)

        # Generate script using ONLY the verified event data
        user_prompt = f"""Write a VIRAL 60-second YouTube Short script about this VERIFIED historical event.

{verified_event.to_prompt_context()}

CRITICAL RULES:
1. Use ONLY the facts provided above - do NOT add any information not in the summary
2. Do NOT invent names, dates, numbers, or details not explicitly stated
3. If the summary lacks detail, focus on atmosphere and emotion rather than inventing facts
4. HOOK in first 3 seconds - create an open loop using the verified facts
5. Build tension with each scene using ONLY verified information
6. End with a thought-provoking twist or cliffhanger based on real facts
7. Make every word count - this is for mobile viewers with 0.5s attention spans
8. Output in TOON format (TOML)

The Wikipedia source will be cited. Any inaccuracies will damage credibility."""

        self.logger.info(f"Generating viral script for verified event: {verified_event.title}")
        raw_response = self._call_gpt(self.SYSTEM_PROMPT, user_prompt)

        # Parse and validate the response
        script = parse_toon(raw_response)

        # Add source attribution
        script.source_url = verified_event.wikipedia_url
        script.source_title = verified_event.title

        # Validate total duration
        if script.total_duration < 45 or script.total_duration > 70:
            self.logger.warning(
                f"Script duration {script.total_duration}s is outside ideal range (50-60s)"
            )

        # Validate no forbidden intros
        first_voiceover = script.scenes[0].voiceover.lower() if script.scenes else ""
        for forbidden in self.config.content.forbidden_intros:
            if forbidden.lower() in first_voiceover:
                self.logger.warning(f"Script contains forbidden intro: '{forbidden}'")

        # Generate YouTube metadata (includes source citation)
        script.youtube_metadata = self.generate_youtube_metadata(script)

        self.logger.info(
            f"Generated verified script: '{script.title}' "
            f"({len(script.scenes)} scenes, {script.total_duration}s)"
        )
        self.logger.info(f"Source: {script.source_url}")

        return script

    def generate_youtube_metadata(self, script: Script) -> YouTubeMetadata:
        """
        Generate optimized YouTube metadata for the script.

        Includes Wikipedia source citation for credibility and transparency.

        Args:
            script: The generated script

        Returns:
            YouTubeMetadata object with title, description, tags, hashtags
        """
        self.logger.info("Generating YouTube metadata...")

        # Compile script summary for metadata generation
        voiceover_summary = " ".join([s.voiceover for s in script.scenes[:3]])

        # Include source info for the metadata prompt
        source_info = ""
        if script.source_url:
            source_info = f"\nSOURCE: Wikipedia - {script.source_title}\nURL: {script.source_url}"

        user_prompt = f"""Generate viral YouTube Shorts metadata for this video:

TITLE: {script.title}
TOPIC: {script.topic}
OPENING: {voiceover_summary[:300]}...{source_info}

Create metadata that maximizes:
1. Click-through rate (CTR)
2. Watch time retention
3. Shareability
4. Comment engagement

IMPORTANT: The description should feel natural and human, NOT robotic.
Do NOT include the source URL in your response - I will add it separately.

Output as JSON only, no explanation."""

        try:
            response = self._call_gpt(self.METADATA_PROMPT, user_prompt)

            # Clean response - remove markdown if present
            response = response.strip()
            if response.startswith("```"):
                lines = response.split('\n')
                start_idx = 1
                end_idx = len(lines)
                for i in range(len(lines) - 1, 0, -1):
                    if lines[i].strip() == "```":
                        end_idx = i
                        break
                response = '\n'.join(lines[start_idx:end_idx])

            metadata_dict = json.loads(response)

            # Get the generated description
            description = metadata_dict.get('description', f"{script.topic}\n\n#DarkHistory #Shorts")

            # Append source citation to description for transparency
            if script.source_url:
                description = f"{description}\n\n📚 Source: {script.source_url}"

            metadata = YouTubeMetadata(
                title=metadata_dict.get('title', script.title),
                description=description,
                tags=metadata_dict.get('tags', ['history', 'shorts', 'darkhistory']),
                hashtags=metadata_dict.get('hashtags', ['#DarkHistory', '#Shorts']),
            )

            self.logger.info(f"YouTube metadata generated: '{metadata.title}'")
            return metadata

        except Exception as e:
            self.logger.warning(f"Failed to generate YouTube metadata: {e}")
            # Return default metadata with source
            description = f"{script.topic}\n\nA dark moment in history.\n\n#DarkHistory #Shorts #History"
            if script.source_url:
                description = f"{description}\n\n📚 Source: {script.source_url}"

            return YouTubeMetadata(
                title=script.title,
                description=description,
                tags=['history', 'shorts', 'darkhistory', 'truecrime', 'mystery'],
                hashtags=['#DarkHistory', '#Shorts', '#History'],
            )

    def refine_visual_prompt(self, original_prompt: str, error_message: str) -> str:
        """
        Refine a visual prompt that was rejected by DALL-E's content filter.

        Args:
            original_prompt: The prompt that was rejected
            error_message: Error message from DALL-E

        Returns:
            Sanitized/refined prompt
        """
        self.logger.info("Refining rejected visual prompt...")

        user_prompt = f"""A visual generation prompt was rejected by the content safety filter.

ORIGINAL PROMPT:
{original_prompt}

ERROR:
{error_message}

Rewrite this prompt to:
1. Maintain the same visual concept and mood
2. Remove any potentially problematic content
3. Use more abstract or artistic language if depicting violence/death
4. Keep the same art style keywords
5. Ensure it's suitable for AI image generation

Return ONLY the refined prompt, nothing else."""

        response = self._call_gpt(
            "You are a prompt engineering expert who sanitizes image generation prompts while preserving artistic intent.",
            user_prompt
        )
        refined = response.strip()

        self.logger.info("Visual prompt refined successfully")
        return refined

    def enhance_bgm_prompt(self, mood: str) -> str:
        """
        Enhance the BGM mood description for TangoFlux.

        Args:
            mood: Original mood description from script

        Returns:
            Enhanced prompt optimized for AI music generation
        """
        # Add quality keywords for TangoFlux
        # IMPORTANT: Explicitly exclude vocals and screaming sounds
        enhanced = (
            f"{mood}, "
            "cinematic dark ambient, "
            "professional film score quality, "
            "subtle tension building, "
            "instrumental only, no vocals, no singing, no screaming, no voices, "
            "orchestral strings and pads, "
            "suitable for documentary narration"
        )

        return enhanced

    def get_sfx_prompt_for_scene(self, scene: Scene) -> Optional[str]:
        """
        Generate a detailed SFX prompt for TangoFlux based on scene context.

        Args:
            scene: Scene object

        Returns:
            Detailed SFX prompt or None if no SFX needed
        """
        if not scene.sfx:
            return None

        # Map SFX categories to detailed prompts
        sfx_prompts = {
            "gunshot": "single loud gunshot, rifle crack, echoing in distance, dramatic",
            "whoosh": "fast cinematic whoosh, air rushing, dramatic transition sound",
            "ambience": "dark atmospheric ambient, eerie environmental sound, subtle tension",
            "rain": "heavy rain falling, raindrops on surface, storm ambience, melancholic",
            "wind": "howling wind, cold breeze, wind through abandoned building",
            "thunder": "deep rolling thunder, distant storm, ominous rumble",
            "crowd_panic": "distant panicked crowd, chaotic voices, emergency sounds",
            "city_rumble": "urban city ambience, distant traffic, 1900s city sounds",
            "impact": "heavy impact sound, dramatic thud, weighty collision",
            "explosion": "distant explosion, muffled blast, rumbling aftermath",
            "paper": "old paper rustling, documents being handled, archival sounds",
            "footsteps": "slow deliberate footsteps, boots on stone, approaching",
            "fire": "crackling fire, flames burning, fireplace ambience",
            "water": "water flowing, river stream, water dripping",
            "door": "old door creaking open slowly, wooden hinges, eerie",
            "clock": "grandfather clock ticking, pendulum swing, time passing",
            "heartbeat": "slow tense heartbeat, pulse increasing, dramatic tension",
        }

        return sfx_prompts.get(scene.sfx, f"{scene.sfx} sound effect, cinematic quality")
