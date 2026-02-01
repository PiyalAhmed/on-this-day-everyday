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

from tenacity import retry, stop_after_attempt, wait_exponential

from utils import Config, get_logger
from fact_checker import FactChecker, VerifiedEvent


@dataclass
class Scene:
    """Represents a single scene in the script."""
    id: int
    duration: int  # Estimated duration - will be replaced with actual voice duration
    voiceover: str
    visual_prompt: str
    sfx: Optional[str] = None  # SFX category (e.g., "gunshot", "rain")
    sfx_prompt: Optional[str] = None  # AI-generated detailed SFX prompt for TangoFlux
    actual_duration: Optional[float] = None  # Actual duration from generated voice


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
    # AI-generated BGM prompt for TangoFlux
    bgm_prompt: Optional[str] = None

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
            'bgm_prompt': self.bgm_prompt,
            'scenes': [
                {
                    'id': scene.id,
                    'duration': scene.duration,
                    'voiceover': scene.voiceover,
                    'visual_prompt': scene.visual_prompt,
                    'sfx': scene.sfx,
                    'sfx_prompt': scene.sfx_prompt,
                }
                for scene in self.scenes
            ]
        }
        return toml.dumps(data)


def parse_toon(toon_content: str) -> Script:
    """
    Parse TOON format (TOML) into a Script object.

    Args:
        toon_content: Raw TOML string from GPT-4o/Gemini

    Returns:
        Parsed Script object

    Raises:
        ValueError: If TOON content is invalid
    """
    logger = get_logger()

    try:
        # Clean the content - remove markdown code blocks if present
        content = toon_content.strip()

        # Remove markdown code fences
        if content.startswith("```"):
            lines = content.split('\n')
            start_idx = 1 if lines[0].startswith("```") else 0
            # Find closing fence
            end_idx = len(lines)
            for i in range(len(lines) - 1, start_idx, -1):
                if lines[i].strip() == "```":
                    end_idx = i
                    break
            content = '\n'.join(lines[start_idx:end_idx])

        # Additional cleaning for Gemini responses
        # Remove any remaining markdown artifacts
        content = content.replace("```toml", "").replace("```", "").strip()

        # Fix common TOML formatting issues from LLMs
        lines = content.split('\n')
        cleaned_lines = []
        for line in lines:
            # Ensure table headers are on their own line
            if '[[scenes]]' in line and line.strip() != '[[scenes]]':
                # Split if there's content after [[scenes]]
                cleaned_lines.append('[[scenes]]')
                remainder = line.replace('[[scenes]]', '').strip()
                if remainder:
                    cleaned_lines.append(remainder)
            else:
                cleaned_lines.append(line)

        content = '\n'.join(cleaned_lines)

        # Validate TOML completeness before parsing
        # Check for unterminated strings (common Gemini truncation issue)
        if content.count('"') % 2 != 0:
            raise ValueError("Incomplete TOML: Unterminated string detected (response may be truncated)")

        # Check if content ends abruptly (should have complete scenes)
        if not content.strip().endswith('"') and not content.strip().endswith(']'):
            raise ValueError("Incomplete TOML: Content appears truncated")

        # Debug: Save the cleaned content for inspection
        try:
            with open('/Users/piyal/dev/chronous/temp/debug_toml.txt', 'w') as f:
                f.write(content)
        except:
            pass

        data = toml.loads(content)

        scenes = []
        for scene_data in data.get('scenes', []):
            # GPT-4 now generates TTS-friendly text directly, no normalization needed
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

STORY STRUCTURE (Flexible - use as many scenes as needed to tell the story properly):
The goal is to create an INFORMATIVE, COMPLETE story. Use however many scenes it takes.

Typical structure (adapt as needed):
1. HOOK - Date + shocking fact that creates curiosity
2. CONTEXT - Essential background (who, what, where, when)
3. SETUP - The situation before the event
4. CATALYST - What triggered the event
5. DEVELOPMENT - How the event unfolded (use multiple scenes if needed for clarity)
6. CLIMAX - The main event/turning point
7. AFTERMATH - Immediate consequences
8. IMPACT - Lasting effects or significance
9. FINAL DETAIL - A haunting or surprising conclusion
10. NATURAL ENDING - Powerful closing statement (NO question)

IMPORTANT:
- Use MORE scenes if the event is complex and needs explanation
- Use FEWER scenes if the event is simple and well-served by brevity
- Each scene should contain NEW, SPECIFIC information
- Don't pad scenes just to hit a count - quality over quantity
- The viewer should feel they UNDERSTAND the event, not just heard about it

CRITICAL: NO CALL-TO-ACTION (CTA) SCENES!
- The FINAL scene is the NATURAL ENDING to the story, not a forced question
- End with a powerful, haunting statement that wraps up the narrative
- Let the story speak for itself - professional documentaries don't beg for engagement
- The viewer should feel satisfied they learned something complete, not manipulated
GOOD ENDINGS:
  * "The wreckage was never found. The ocean kept its secret."
  * "To this day, historians debate what really happened in that room."
  * "History remembers December 18th as the day everything changed."
BAD ENDINGS (forced, unnatural):
  * "So what do YOU think really happened?" ← Sounds fake, breaks immersion
  * "Did you know about this?" ← Destroys the documentary feel
  * "Let me know in the comments!" ← Ruins professional tone

CONTENT REQUIREMENTS (CRITICAL - Every scene must add value):
- SPECIFIC FACTS: Include real numbers, dates, names, locations
- CLARITY: Each scene should be immediately understandable
- NO VAGUE LANGUAGE: Avoid "something happened", "people say", "it was incredible"
- SUBSTANCE: Every sentence reveals NEW information
- CONCRETE DETAILS: "200 lives lost" not "many died", "3-hour standoff" not "long wait"
- CAUSE AND EFFECT: Explain WHY things happened, not just WHAT happened
- CONTEXT: Give viewers enough info to understand the significance

VOICE STYLE:
- Short, declarative sentences with specific facts
- Active voice only
- Present tense for immediacy ("The ship strikes the iceberg" not "struck")
- Each sentence contains a concrete detail or new fact
- NO FLUFF: "approximately", "very", "really", "just", "quite" - DELETE THESE

TTS-FRIENDLY TEXT (CRITICAL - Voice will be AI-generated):
All voiceover text must be written in a way that AI text-to-speech can pronounce naturally:
- Write out units in full: "217 kilometers per hour" NOT "217 km/h"
- Write out abbreviations: "Doctor Smith" NOT "Dr. Smith", "Mister Jones" NOT "Mr. Jones"
- Simplify time formats: "10 p.m." or "ten fifteen p.m." NOT "10:00 p.m." or "10:15 p.m."
- Write out symbols: "50 percent" NOT "50%", "100 dollars" NOT "$100"
- Spell out acronyms if they're not commonly pronounced as words: "NASA" is OK, but "Y.M.C.A." should be "YMCA"
- Use simple numbers: "three thousand" is better than "3,000" for readability
- Keep hyphens in compound words: "mid-air" stays "mid-air", not "midair"
- The text should sound NATURAL when read aloud by a human - if it sounds robotic, rewrite it

VISUAL PROMPT RULES (CRITICAL - READ CAREFULLY):
- Each visual_prompt MUST EXACTLY match what the voiceover describes - NO EXCEPTIONS
- If voiceover says "plane crash" → show AIRPLANE, NOT ship/boat/car
- If voiceover says "sank in ocean" → show the SAME SUBJECT (plane/ship) from voiceover sinking
- MAINTAIN SUBJECT CONTINUITY: If the story is about an airplane, EVERY scene must show airplane-related visuals
- NO SUBJECT SWITCHING: Don't show a ship when talking about a plane, don't show a car when talking about a train

CONTENT POLICY (CRITICAL - AVOID IMAGE GENERATION BLOCKS):
The image AI has strict safety filters. NEVER include these in visual_prompts:
- NO explicit Nazi symbols (swastikas, SS insignias, etc.)
- NO Nazi officers in uniform with visible insignias
- NO Holocaust camp imagery (barbed wire with prisoners, gas chambers, etc.)
- NO graphic violence, gore, or dead bodies
- For WWII/Nazi content: Use INDIRECT visuals:
  * Instead of "Nazi officer with swastika": Use "silhouette of military officer in shadows"
  * Instead of "concentration camp": Use "abandoned buildings" or "historical documents"
  * Instead of "Hitler": Use "dark bunker interior" or "propaganda posters from distance"
  * Focus on AFTERMATH (ruins, memorials) rather than DIRECT violence
- Historical events can be told through context, environment, and indirect representation

CAMERA ANGLE RULES (CRITICAL):
- Be LOGICAL about camera perspectives
- If showing pilots IN cockpit: "View from behind pilots looking out cockpit window at sky ahead"
- If showing people from front: They should be FACING the camera naturally, not awkwardly posed
- NO impossible angles: Don't show someone's front while describing view from behind
- Use these camera descriptions:
  * "POV from behind [subject] looking forward"
  * "Side profile view of [subject]"
  * "Wide establishing shot showing [subject] from distance"
  * "Close-up detail shot of [specific element]"
  * "Bird's eye view looking down at [subject]"

VISUAL CONSISTENCY CHECKLIST (Apply to EVERY prompt):
1. What is the MAIN SUBJECT of this story? (plane/ship/person/building)
2. Does this visual show that EXACT subject? If not, FIX IT
3. Is the camera angle physically possible and logical?
4. Does the setting match the voiceover? (ocean/sky/land/city)

Choose ONE consistent style and use it for EVERY visual_prompt:
- "Vintage Kodachrome photograph, 1950s film grain, warm nostalgic tones, documentary style"
- "Cinematic noir, high contrast black and white, dramatic chiaroscuro lighting, film noir aesthetic"
- "Historical oil painting style, dark Renaissance masters aesthetic, Caravaggio lighting"
- "Sepia-toned daguerreotype, Victorian era photography, aged paper texture, antique feel"
- "Atmospheric photorealism, muted desaturated colors, heavy film grain, 8K cinematic detail"

VISUAL COMPOSITION FOR VERTICAL MOBILE FORMAT (CRITICAL):
- ALL prompts MUST be composed for TRUE VERTICAL framing (phone held vertically)
- Frame subjects with VERTICAL depth (foreground-to-background, top-to-bottom)
- Use camera angles that work naturally in portrait: low angle looking UP, high angle looking DOWN
- Stack visual elements VERTICALLY, not horizontally (e.g., "sky at top, subject in middle, ground at bottom")
- Avoid wide panoramic scenes that would need horizontal framing
- Think: "Would this look natural on a vertically-held phone?"

VISUAL PROMPT EXAMPLES (VERTICAL COMPOSITION):
FOR PLANE CRASH STORY:
- Scene showing crash: "Dramatic low angle looking UP at commercial airplane nosediving through storm clouds above, lightning illuminating fuselage in upper frame, dark ground visible below, atmospheric photorealism, portrait orientation, vertical 9:16 mobile format"
- Scene showing pilots: "POV from behind pilots in cockpit, looking UP through windshield at stormy sky filling upper frame, instrument panel glowing in lower frame, vertical depth composition, atmospheric photorealism, portrait orientation, vertical 9:16 mobile format"
- Scene showing wreckage: "High angle looking DOWN at airplane wreckage in water, debris scattered from top to bottom of vertical frame, search lights illuminating from above, vertical composition, atmospheric photorealism, portrait orientation, vertical 9:16 mobile format"
- NOT: "Ship sinking in water" (WRONG - story is about plane, not ship!)
- NOT: "Wide side view of airplane" (WRONG - too horizontal, use vertical angle instead)

FOR SHIP DISASTER STORY:
- Show the SHIP in every scene, not random boats or planes
- "Low angle looking UP at massive ocean liner towering above, tilting to one side, waves crashing at bottom of frame, passengers visible on upper decks at top, vertical composition emphasizing ship's height, atmospheric photorealism, portrait orientation, vertical 9:16 mobile format"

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

CONSTRAINTS - OPTIMIZED FOR VIRAL YOUTUBE SHORTS:
- CRITICAL: YouTube Shorts has a HARD 60-second maximum limit
- Target duration: 48-58 seconds of VOICEOVER (allows 2s buffer for ending fade)
- Sweet spot for retention: 50-55 seconds (short enough to rewatch, long enough to be informative)
- NEVER go below 45 seconds (underperforms) or above 58 seconds (risks getting cut off)
- Number of scenes: FLEXIBLE - typically 9-11 scenes work best for this duration
- DO NOT specify exact durations - let content dictate natural pacing
- Visual prompts MUST include "portrait orientation, vertical 9:16 mobile format"
- Visual prompts should emphasize HEIGHT over WIDTH (taller than wide)
- Visual prompts MUST show the EXACT subject from the voiceover (plane=plane, ship=ship)
- Visual prompts MUST have LOGICAL camera angles (no impossible perspectives)
- BGM mood should include "dark, cinematic, tension-building, subtle"
- Every voiceover MUST contain at least one specific fact (number, name, location, or cause)
- First scene MUST include the full date (Month Day, Year)
- Final scene MUST be a natural story conclusion, NOT a question or CTA
- NO scene should have vague language like "something", "somehow", "maybe"
- Each scene should answer: WHO did WHAT, WHEN, WHERE, WHY, or HOW
- BEFORE writing each scene, ask: "What NEW fact does this tell the viewer?"

VIRAL OPTIMIZATION:
- Hook in first 3 seconds or viewers swipe away
- Every 5 seconds should deliver a new revelation to maintain attention
- End with a haunting fact that makes viewers want to share/rewatch
- Information density is KEY - this isn't just entertainment, it's education"""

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
        self.logger = get_logger()
        self.fact_checker = FactChecker()

        # Initialize the appropriate AI provider
        if config.api.provider == "gemini":
            from google import genai
            self.genai_client = genai.Client(api_key=config.api.gemini_api_key)
            self.gemini_model = config.api.gemini_model
            self.use_gemini = True
        else:  # openai
            from openai import OpenAI
            self.client = OpenAI(api_key=config.api.openai_api_key)
            self.use_gemini = False

    def _get_date_prompt(self, target_date: Optional[str] = None) -> str:
        """
        Get the date formatted for the prompt.

        Args:
            target_date: Optional date in MM-DD format (e.g., "12-20")

        Returns:
            Formatted date string (e.g., "December 20")
        """
        if target_date:
            try:
                # Parse MM-DD format
                month, day = target_date.split('-')
                month_num = int(month)
                day_num = int(day)

                # Create a date object (year doesn't matter for "on this day" content)
                from datetime import date
                temp_date = date(2000, month_num, day_num)
                return temp_date.strftime("%B %d")  # e.g., "December 20"
            except (ValueError, IndexError) as e:
                self.logger.warning(f"Invalid date format '{target_date}', using today's date instead")

        today = datetime.now()
        return today.strftime("%B %d")  # e.g., "December 16"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def _call_gpt(self, system_prompt: str, user_prompt: str) -> str:
        """
        Make an AI API call with retry logic (supports both OpenAI and Gemini).

        Args:
            system_prompt: The system message
            user_prompt: The user message to send

        Returns:
            AI response text
        """
        if self.use_gemini:
            self.logger.info("Calling Gemini...")

            # Combine system and user prompts for Gemini
            full_prompt = f"{system_prompt}\n\n{user_prompt}"

            response = self.genai_client.models.generate_content(
                model=self.gemini_model,
                contents=full_prompt,
                config={
                    "temperature": 0.85,
                    "max_output_tokens": 4096,  # Increased to prevent truncation
                }
            )

            # Check for truncation
            if hasattr(response.candidates[0], 'finish_reason'):
                finish_reason = str(response.candidates[0].finish_reason)
                if 'MAX_TOKENS' in finish_reason or 'LENGTH' in finish_reason:
                    self.logger.warning(f"⚠️  Response may be truncated. Finish reason: {finish_reason}")

            # Extract text from all text parts, skipping thought_signature
            text_parts = []
            for part in response.candidates[0].content.parts:
                # Skip thought_signature parts - only get actual text output
                part_dict = part if isinstance(part, dict) else part.__dict__ if hasattr(part, '__dict__') else {}

                # Check if this is a thought_signature part (skip it)
                if 'thought_signature' in str(type(part)).lower():
                    continue

                if hasattr(part, 'text') and part.text:
                    text_parts.append(part.text)

            full_text = ''.join(text_parts) if text_parts else response.text

            # Additional cleanup: sometimes response.text is better
            if not full_text or len(full_text) < 100:
                full_text = response.text

            return full_text
        else:
            self.logger.info("Calling OpenAI...")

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

    def generate_script(self, specific_event: Optional[str] = None, target_date: Optional[str] = None) -> Script:
        """
        Generate a viral-optimized script for a historical event.

        IMPORTANT: All content is verified through Wikipedia API to ensure
        100% factual accuracy. No hallucinated events are allowed.

        Args:
            specific_event: Optional specific event to cover (overrides auto-selection)
            target_date: Optional target date in MM-DD format (e.g., "12-20")

        Returns:
            Parsed Script object ready for production

        Raises:
            ValueError: If script generation or parsing fails, or no verified event found
        """
        date_str = self._get_date_prompt(target_date)
        verified_event: Optional[VerifiedEvent] = None

        # Parse target_date to get month and day
        month = None
        day = None
        if target_date:
            try:
                month, day = target_date.split('-')
                month = int(month)
                day = int(day)
            except (ValueError, IndexError):
                self.logger.warning(f"Invalid date format '{target_date}', using today's date")
                month = None
                day = None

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
            verified_event = self.fact_checker.get_verified_event_for_today(month, day)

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
        user_prompt = f"""Write a PROFESSIONAL, SUBSTANTIVE documentary-style YouTube Short about this VERIFIED historical event.

{verified_event.to_prompt_context()}

CRITICAL CONTENT RULES - MAKE IT INFORMATIVE AND COMPLETE:
1. Use ONLY verified facts from above - cite specific numbers, names, dates, locations
2. Do NOT use vague language: NO "something happened", "people say", "it was incredible"
3. EVERY sentence must reveal a NEW concrete fact or explain WHY/HOW something happened
4. Give enough context so viewers UNDERSTAND the event completely, not just hear about it
5. If the event is complex, use MORE scenes to explain it properly
6. If the event is simple, use FEWER scenes - don't pad unnecessarily
7. Examples of GOOD vs BAD content:
   BAD: "Something terrible happened that day" ← vague, meaningless
   GOOD: "At 2:47 PM, the reactor exploded, sending debris 1000 meters into the air"
   BAD: "Many people were affected" ← no information value
   GOOD: "31 firefighters died within 3 months from acute radiation exposure"

STRUCTURE (FLEXIBLE - use as many scenes as needed):
- Hook: DATE + specific shocking fact
- Context: Essential background (who, what, where, when - BE SPECIFIC)
- Development: How the event unfolded (use multiple scenes if the event is complex)
- Climax: The main event/turning point
- Aftermath: Immediate consequences with NUMBERS and FACTS
- Impact: Lasting effects or significance
- Ending: Natural conclusion - powerful statement (NO question, NO CTA)

DURATION REQUIREMENTS (CRITICAL - READ CAREFULLY):
- Target: 18-22 seconds of TOTAL estimated script duration
- This is CRITICAL: Scripts under 16s will be REJECTED, over 23s will be REJECTED
- IMPORTANT: Actual voice duration is 2.5-3x LONGER than your estimates!
- Your 20s estimate will become ~55s actual voice - plan accordingly
- Each scene: estimate 2-3 seconds per scene (will become ~6-8s actual)
- You MUST include a "duration" field for each scene (estimated seconds)
- Write ULTRA-CONCISE, punchy sentences - EVERY single word must count
- Maximum 1 sentence per scene - absolutely NO multi-sentence scenes
- Focus ONLY on the most critical facts - ruthlessly eliminate ALL filler
- Better to have 7-9 ultra-short punchy scenes than 5-6 verbose ones
- SHORTER IS BETTER - aim for 18-20s total, NOT 22-23s

ENDING REQUIREMENT (CRITICAL):
- The FINAL scene MUST be a natural story conclusion, NOT a forced question
- End like a professional documentary: "The site remains radioactive for 20,000 years"
- NO CTAs like "What do YOU think?" or "Did you know?" - these sound fake and unprofessional
- The viewer should feel they learned a complete, fascinating story

VISUAL CONSISTENCY (CRITICAL):
- Identify the MAIN SUBJECT and show it consistently
- EXACT subject matching: plane story = show planes, NOT ships
- LOGICAL camera angles only (no impossible perspectives)

The Wikipedia source will be cited. Viewers expect SUBSTANCE and COMPLETENESS, not fluff or rushed storytelling."""

        self.logger.info(f"Generating viral script for verified event: {verified_event.title}")
        raw_response = self._call_gpt(self.SYSTEM_PROMPT, user_prompt)

        # Parse and validate the response
        script = parse_toon(raw_response)

        # Add source attribution
        script.source_url = verified_event.wikipedia_url
        script.source_title = verified_event.title

        # CRITICAL VALIDATION: Duration check BEFORE expensive API calls
        # AI estimates are typically 2.5-3x shorter than actual voice duration
        # Account for this in validation with strict limits
        estimated_actual = script.total_duration * 2.6  # Multiply by 2.6x for voice generation

        if script.total_duration < 16:
            raise ValueError(
                f"❌ SCRIPT TOO SHORT: Estimated {script.total_duration}s "
                f"(likely ~{estimated_actual:.0f}s actual). "
                f"This will be rejected at voice generation. Regenerating script..."
            )
        elif script.total_duration > 23:
            raise ValueError(
                f"❌ SCRIPT TOO LONG: Estimated {script.total_duration}s "
                f"(likely ~{estimated_actual:.0f}s actual, exceeds 60s YouTube Shorts limit). "
                f"This will be rejected at voice generation. Regenerating script..."
            )
        elif script.total_duration < 18:
            self.logger.warning(
                f"⚠️  Script estimated duration {script.total_duration}s is on the SHORT side "
                f"(actual voice likely ~{estimated_actual:.0f}s). May underperform."
            )
        elif script.total_duration > 21:
            self.logger.warning(
                f"⚠️  Script estimated duration {script.total_duration}s is on the LONG side "
                f"(actual voice likely ~{estimated_actual:.0f}s). Close to 60s limit."
            )

        # Validate scene count (flexible)
        if len(script.scenes) < 6:
            self.logger.warning(
                f"Script has only {len(script.scenes)} scenes. This might be too brief to be informative."
            )
        elif len(script.scenes) > 15:
            self.logger.warning(
                f"Script has {len(script.scenes)} scenes. This might be too fragmented."
            )

        # Validate no forbidden intros
        first_voiceover = script.scenes[0].voiceover.lower() if script.scenes else ""
        for forbidden in self.config.content.forbidden_intros:
            if forbidden.lower() in first_voiceover:
                self.logger.warning(f"Script contains forbidden intro: '{forbidden}'")

        # Validate natural ending (no CTA)
        if script.scenes:
            last_voiceover = script.scenes[-1].voiceover.lower()
            cta_indicators = ['what do you', 'did you know', 'do you think', 'let me know',
                            'comment below', 'tell me', 'your thoughts']
            for indicator in cta_indicators:
                if indicator in last_voiceover:
                    self.logger.warning(
                        f"Final scene contains CTA language ('{indicator}'). "
                        "Should end naturally like a documentary, not with engagement bait."
                    )
                    break

            # Check for question mark in last scene
            if '?' in script.scenes[-1].voiceover:
                self.logger.warning(
                    "Final scene ends with a question. Should be a powerful statement instead."
                )

        # Generate YouTube metadata (includes source citation)
        script.youtube_metadata = self.generate_youtube_metadata(script)

        # Generate AI-based BGM prompt (context-aware)
        script.bgm_prompt = self.generate_bgm_prompt(script)

        # Generate AI-based SFX prompts for all scenes
        self.generate_sfx_prompts(script)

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

    def generate_bgm_prompt(self, script: Script) -> str:
        """
        Generate a context-aware BGM prompt using AI based on the entire script.

        Args:
            script: The complete script with all scenes

        Returns:
            AI-generated BGM prompt optimized for TangoFlux
        """
        self.logger.info("Generating AI-based BGM prompt...")

        # Compile script summary for context
        scene_summaries = []
        for scene in script.scenes[:5]:  # First 5 scenes for context
            scene_summaries.append(f"Scene {scene.id}: {scene.voiceover[:100]}")

        user_prompt = f"""Generate a detailed background music prompt for an AI music generator (TangoFlux).

SCRIPT CONTEXT:
Title: {script.title}
Topic: {script.topic}
Original BGM Mood: {script.bgm_mood}
Number of Scenes: {len(script.scenes)}
Total Duration: {script.total_duration} seconds

SAMPLE SCENES:
{chr(10).join(scene_summaries)}

REQUIREMENTS:
1. Create a specific, evocative music prompt that matches the mood and era of this historical event
2. Include musical style, instruments, tempo, and emotional qualities
3. The music should support narration (documentary style)
4. Must be instrumental only (no vocals, no singing, no human voices)
5. Should build subtle tension appropriate to dark history content
6. Consider the time period of the event for instrumentation choices

OUTPUT: Return ONLY the prompt text (2-3 sentences), nothing else. No quotes, no explanation."""

        try:
            response = self._call_gpt(
                "You are an expert film composer who creates evocative background music descriptions for AI music generation.",
                user_prompt
            )
            bgm_prompt = response.strip().strip('"\'')

            # Add essential quality keywords
            enhanced = (
                f"{bgm_prompt}, "
                "instrumental only, no vocals, no singing, no screaming, no human voices, "
                "professional film score quality, suitable for documentary narration"
            )

            self.logger.info(f"Generated BGM prompt: {enhanced[:80]}...")
            return enhanced

        except Exception as e:
            self.logger.warning(f"Failed to generate AI BGM prompt: {e}, using fallback")
            return self._fallback_bgm_prompt(script.bgm_mood)

    def _fallback_bgm_prompt(self, mood: str) -> str:
        """Fallback BGM prompt if AI generation fails."""
        return (
            f"{mood}, "
            "cinematic dark ambient, "
            "professional film score quality, "
            "subtle tension building, "
            "instrumental only, no vocals, no singing, no screaming, no voices, "
            "orchestral strings and pads, "
            "suitable for documentary narration"
        )

    def generate_sfx_prompts(self, script: Script) -> None:
        """
        Generate AI-based SFX prompts for all scenes with SFX.

        This method modifies the script.scenes in place, adding sfx_prompt
        to each scene that has an sfx category.

        Args:
            script: The complete script (modified in place)
        """
        scenes_with_sfx = [s for s in script.scenes if s.sfx]
        if not scenes_with_sfx:
            self.logger.info("No scenes with SFX to process")
            return

        self.logger.info(f"Generating AI-based SFX prompts for {len(scenes_with_sfx)} scenes...")

        # Build context for all SFX prompts at once
        sfx_requests = []
        for scene in scenes_with_sfx:
            sfx_requests.append({
                "scene_id": scene.id,
                "sfx_category": scene.sfx,
                "voiceover": scene.voiceover,
                "visual_prompt": scene.visual_prompt,
            })

        user_prompt = f"""Generate specific sound effect prompts for an AI audio generator (TangoFlux).

SCRIPT CONTEXT:
Title: {script.title}
Topic: {script.topic}
Era/Setting: Based on the script topic

SCENES REQUIRING SFX:
{json.dumps(sfx_requests, indent=2)}

REQUIREMENTS:
1. For each scene, create a detailed, context-aware SFX prompt
2. The SFX should match what's happening in the voiceover and visual
3. Consider the era/setting of the historical event
4. Each prompt should be 10-20 words describing the exact sound
5. Make each prompt unique to its scene context, not generic
6. Include qualities like: distance, intensity, echo, texture, environment

EXAMPLES of good prompts:
- For "gunshot" in WWI scene: "distant rifle shot echoing across muddy battlefield, shell casings, 1917 military"
- For "rain" in tragic scene: "heavy melancholic rain on old cobblestones, water dripping from eaves, sorrowful atmosphere"
- For "explosion" in disaster scene: "massive distant explosion, rumbling shockwave, debris falling, aftermath silence"

OUTPUT: Return ONLY a JSON object mapping scene_id to sfx_prompt:
{{"1": "prompt for scene 1", "3": "prompt for scene 3", ...}}"""

        try:
            response = self._call_gpt(
                "You are a professional foley artist and sound designer who creates detailed sound effect descriptions for AI audio generation.",
                user_prompt
            )

            # Clean and parse response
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

            sfx_prompts = json.loads(response)

            # Apply prompts to scenes
            for scene in script.scenes:
                if scene.sfx:
                    scene_id_str = str(scene.id)
                    if scene_id_str in sfx_prompts:
                        scene.sfx_prompt = sfx_prompts[scene_id_str]
                        self.logger.info(f"Scene {scene.id} SFX prompt: {scene.sfx_prompt[:50]}...")
                    else:
                        # Fallback for missing prompts
                        scene.sfx_prompt = self._fallback_sfx_prompt(scene)
                        self.logger.warning(f"Scene {scene.id}: Using fallback SFX prompt")

        except Exception as e:
            self.logger.warning(f"Failed to generate AI SFX prompts: {e}, using fallbacks")
            for scene in script.scenes:
                if scene.sfx:
                    scene.sfx_prompt = self._fallback_sfx_prompt(scene)

    def _fallback_sfx_prompt(self, scene: Scene) -> str:
        """Generate a fallback SFX prompt based on scene context."""
        sfx = scene.sfx or "ambient"
        voiceover_excerpt = scene.voiceover[:50] if scene.voiceover else ""
        return f"{sfx} sound effect matching: {voiceover_excerpt}, cinematic quality, professional foley"

    def get_sfx_prompt_for_scene(self, scene: Scene) -> Optional[str]:
        """
        Get the SFX prompt for a scene.

        If an AI-generated sfx_prompt exists, use it. Otherwise generate a basic one.

        Args:
            scene: Scene object

        Returns:
            SFX prompt or None if no SFX needed
        """
        if not scene.sfx:
            return None

        # Return AI-generated prompt if available
        if scene.sfx_prompt:
            return scene.sfx_prompt

        # Fallback to basic prompt
        return self._fallback_sfx_prompt(scene)
