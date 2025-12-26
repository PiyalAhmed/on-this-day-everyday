"""
Chronos Fact Checker Module
===========================
Ensures all historical content is factually accurate using verified sources.
Uses Wikipedia API as the primary source for historical events.

Event selection powered by local Ollama LLM (llama3.2-vision:11b) for
intelligent viral potential assessment.
"""

import json
import requests
from datetime import datetime
from dataclasses import dataclass
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential

from utils import get_logger


@dataclass
class VerifiedEvent:
    """A historically verified event from Wikipedia."""
    title: str
    summary: str
    date: str
    year: int
    wikipedia_url: str
    categories: list[str]
    # Additional data for richer context
    event_text: str  # Original event text from API
    description: str  # Short description from API

    def to_prompt_context(self) -> str:
        """Format event for use in GPT prompt with all available context."""
        return f"""VERIFIED HISTORICAL EVENT (Source: Wikipedia)
Title: {self.title}
Date: {self.date}
Year: {self.year}

EVENT DESCRIPTION:
{self.event_text}

DETAILED SUMMARY:
{self.summary}

Wikipedia URL: {self.wikipedia_url}

IMPORTANT: Only use facts from the above information. Do not add or invent details."""


class FactChecker:
    """
    Fact checker that retrieves verified historical events from Wikipedia.

    Uses the Wikipedia API to ensure all content is factually accurate
    and properly sourced. Event selection is powered by local Ollama LLM
    for intelligent viral potential assessment.
    """

    WIKIPEDIA_API = "https://en.wikipedia.org/api/rest_v1"
    WIKIPEDIA_ACTION_API = "https://en.wikipedia.org/w/api.php"
    OLLAMA_API = "http://localhost:11434/api/generate"
    OLLAMA_MODEL = "llama3.2-vision:11b"

    def __init__(self):
        self.logger = get_logger()
        self._session = requests.Session()
        self._session.headers.update({
            'User-Agent': 'Chronos/1.0 (Historical Video Generator; Educational Purpose)'
        })

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def get_events_on_this_day(self, month: int = None, day: int = None) -> list[dict]:
        """
        Get historical events that occurred on a specific day from Wikipedia.

        Args:
            month: Month (1-12), defaults to today
            day: Day of month, defaults to today

        Returns:
            List of events with date, year, text, and pages (Wikipedia links)
        """
        if month is None or day is None:
            today = datetime.now()
            month = today.month
            day = today.day

        self.logger.info(f"Fetching verified events for {month}/{day} from Wikipedia...")

        url = f"{self.WIKIPEDIA_API}/feed/onthisday/events/{month}/{day}"

        response = self._session.get(url, timeout=30)
        response.raise_for_status()

        data = response.json()
        events = data.get('events', [])

        self.logger.info(f"Found {len(events)} verified events on this day")
        return events

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def get_article_summary(self, title: str) -> Optional[dict]:
        """
        Get the summary of a Wikipedia article.

        Args:
            title: Wikipedia article title

        Returns:
            Article summary data or None if not found
        """
        # URL encode the title
        encoded_title = title.replace(' ', '_')
        url = f"{self.WIKIPEDIA_API}/page/summary/{encoded_title}"

        try:
            response = self._session.get(url, timeout=30)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.json()
        except Exception as e:
            self.logger.warning(f"Failed to get article summary for '{title}': {e}")
            return None

    def _call_ollama(self, prompt: str) -> Optional[str]:
        """
        Call local Ollama LLM for intelligent event selection.

        Args:
            prompt: The prompt to send to the model

        Returns:
            Model response or None if failed
        """
        try:
            response = requests.post(
                self.OLLAMA_API,
                json={
                    "model": self.OLLAMA_MODEL,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.3,  # Lower for more consistent selection
                        "num_predict": 500,
                    }
                },
                timeout=120,  # LLM can take time
            )
            response.raise_for_status()
            return response.json().get('response', '')
        except Exception as e:
            self.logger.error(f"Ollama API call failed: {e}")
            return None

    def _format_events_for_llm(self, events: list[dict], max_events: int = 20) -> str:
        """
        Format events into a numbered list for LLM selection.

        Args:
            events: List of Wikipedia events
            max_events: Maximum events to include (to fit context)

        Returns:
            Formatted string of events
        """
        formatted = []
        for i, event in enumerate(events[:max_events]):
            year = event.get('year', 'Unknown')
            text = event.get('text', '')
            pages = event.get('pages', [])

            # Get additional context from first page
            extract = ""
            if pages:
                extract = pages[0].get('extract', '')[:200]
                if extract:
                    extract = f" | Context: {extract}"

            formatted.append(f"{i+1}. [{year}] {text}{extract}")

        return "\n".join(formatted)

    def select_best_event_with_llm(self, events: list[dict]) -> Optional[int]:
        """
        Use Ollama LLM to select the most viral-worthy event.

        Args:
            events: List of Wikipedia events

        Returns:
            Index of the selected event (0-based) or None if failed
        """
        if not events:
            return None

        # Format events for the LLM
        events_text = self._format_events_for_llm(events)

        prompt = f"""You are a viral content expert for YouTube Shorts dark history channel. Your job is to select the ONE event that has the HIGHEST viral potential.

VIRAL CONTENT CRITERIA (in order of importance):
1. SHOCKING/UNEXPECTED - Events that make people say "Wait, what?!" or "I never knew that!"
2. EMOTIONAL IMPACT - Tragedies, mysteries, human drama that triggers strong emotions
3. UNIQUE ANGLE - Lesser-known events or surprising facts about known events
4. VISUAL POTENTIAL - Events that can be depicted in striking imagery
5. SHAREABILITY - Stories people would send to friends ("You won't believe this...")

AVOID:
- Generic military operations or battles (unless extremely dramatic)
- Dry political events (elections, treaties) unless scandalous
- Overdone topics (Titanic, JFK) unless there's a unique angle
- Events with too little detail to tell a compelling story

TODAY'S EVENTS:
{events_text}

TASK: Select the ONE event with the highest viral potential for a 60-second YouTube Short.

RESPOND WITH ONLY THE NUMBER of your selection (e.g., "7" or "12"). Nothing else.
Your selection:"""

        self.logger.info("Asking Ollama to select the most viral event...")
        response = self._call_ollama(prompt)

        if not response:
            self.logger.warning("Ollama failed to respond, falling back to first event")
            return 0

        # Parse the response to get the event number
        try:
            # Extract just the number from the response
            response = response.strip()
            # Handle responses like "7" or "7." or "Event 7" etc.
            import re
            match = re.search(r'\b(\d+)\b', response)
            if match:
                selected_num = int(match.group(1))
                # Convert to 0-based index
                selected_idx = selected_num - 1
                if 0 <= selected_idx < len(events):
                    self.logger.info(f"Ollama selected event #{selected_num}")
                    return selected_idx
                else:
                    self.logger.warning(f"Ollama returned invalid index {selected_num}, using first event")
                    return 0
            else:
                self.logger.warning(f"Could not parse Ollama response: '{response}'")
                return 0
        except Exception as e:
            self.logger.warning(f"Error parsing Ollama response: {e}")
            return 0

    def get_llm_reasoning(self, event: dict) -> Optional[str]:
        """
        Get LLM's reasoning for why this event is viral-worthy.

        Args:
            event: The selected event

        Returns:
            Reasoning string or None
        """
        text = event.get('text', '')
        year = event.get('year', '')
        pages = event.get('pages', [])
        extract = pages[0].get('extract', '') if pages else ''

        prompt = f"""You are a viral content expert. Explain in 2-3 sentences why this historical event would make a compelling viral YouTube Short:

EVENT: [{year}] {text}
CONTEXT: {extract[:300]}

Focus on: What's the hook? What emotion does it trigger? Why would someone share this?

Your analysis (2-3 sentences only):"""

        response = self._call_ollama(prompt)
        return response.strip() if response else None

    def select_best_event(self, events: list[dict]) -> Optional[VerifiedEvent]:
        """
        Select the most compelling event for viral video content using LLM.

        Uses local Ollama LLM (llama3.2-vision:11b) to intelligently assess
        viral potential based on content understanding, not just keywords.

        Args:
            events: List of events from Wikipedia API

        Returns:
            Best event as VerifiedEvent or None
        """
        if not events:
            return None

        # Filter events that have Wikipedia pages (we need sources)
        valid_events = [e for e in events if e.get('pages')]
        if not valid_events:
            self.logger.warning("No events with Wikipedia pages found")
            return None

        # Use LLM to select the best event
        selected_idx = self.select_best_event_with_llm(valid_events)
        if selected_idx is None:
            selected_idx = 0

        best_event = valid_events[selected_idx]

        # Get LLM reasoning for logging
        reasoning = self.get_llm_reasoning(best_event)

        # Log the selection
        self.logger.info("=" * 60)
        self.logger.info("LLM EVENT SELECTION:")
        self.logger.info("=" * 60)
        self.logger.info(f"Selected: [{best_event.get('year')}] {best_event.get('text')[:150]}...")
        if reasoning:
            self.logger.info(f"Reasoning: {reasoning}")
        self.logger.info("=" * 60)

        # Build the VerifiedEvent with all available data
        pages = best_event.get('pages', [])
        main_page = pages[0] if pages else {}
        title = main_page.get('title', '')

        # Get detailed summary from the main Wikipedia page
        summary = self.get_article_summary(title)

        # Extract all useful data from the API response
        event_text = best_event.get('text', '')
        extract = main_page.get('extract', '')
        description = main_page.get('description', '')

        # Use the best available summary
        full_summary = summary.get('extract', extract) if summary else extract

        # Build Wikipedia URL
        if summary:
            wiki_url = summary.get('content_urls', {}).get('desktop', {}).get('page', '')
        else:
            wiki_url = main_page.get('content_urls', {}).get('desktop', {}).get('page', '')

        return VerifiedEvent(
            title=title,
            summary=full_summary,
            date=f"{datetime.now().strftime('%B')} {datetime.now().day}, {best_event.get('year', 'Unknown')}",
            year=best_event.get('year', 0),
            wikipedia_url=wiki_url,
            categories=main_page.get('categories', []),
            event_text=event_text,
            description=description,
        )

    def get_verified_event_for_today(self, month: int = None, day: int = None) -> Optional[VerifiedEvent]:
        """
        Get a verified historical event suitable for viral content.

        Args:
            month: Month (1-12), defaults to today
            day: Day of month, defaults to today

        Returns:
            VerifiedEvent with factual information or None if no suitable event found
        """
        try:
            # Get all events on this day
            events = self.get_events_on_this_day(month, day)

            # Select the best one using LLM
            return self.select_best_event(events)

        except Exception as e:
            self.logger.error(f"Failed to get verified event: {e}")
            return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def verify_specific_event(self, event_description: str) -> Optional[VerifiedEvent]:
        """
        Verify a specific event by searching Wikipedia.

        Args:
            event_description: Description of the event to verify

        Returns:
            VerifiedEvent if found and verified, None otherwise
        """
        self.logger.info(f"Verifying event: '{event_description[:50]}...'")

        # Search Wikipedia for the event
        params = {
            'action': 'query',
            'list': 'search',
            'srsearch': event_description,
            'format': 'json',
            'srlimit': 5,
        }

        response = self._session.get(self.WIKIPEDIA_ACTION_API, params=params, timeout=30)
        response.raise_for_status()

        data = response.json()
        results = data.get('query', {}).get('search', [])

        if not results:
            self.logger.warning(f"No Wikipedia results found for: {event_description}")
            return None

        # Get the top result
        top_result = results[0]
        title = top_result.get('title', '')

        # Get full article summary
        summary = self.get_article_summary(title)

        if not summary:
            return None

        return VerifiedEvent(
            title=title,
            summary=summary.get('extract', ''),
            date='',  # Would need to extract from article
            year=0,
            wikipedia_url=summary.get('content_urls', {}).get('desktop', {}).get('page', ''),
            categories=[],
            event_text=event_description,
            description=summary.get('description', ''),
        )


def test_fact_checker():
    """Test the fact checker with today's events."""
    fc = FactChecker()

    print("Testing Wikipedia On This Day API + Ollama LLM Selection...")
    print("=" * 60)

    event = fc.get_verified_event_for_today()

    if event:
        print(f"\n✓ SELECTED VERIFIED EVENT:")
        print(f"  Title: {event.title}")
        print(f"  Date: {event.date}")
        print(f"  Year: {event.year}")
        print(f"  Description: {event.description}")
        print(f"  URL: {event.wikipedia_url}")
        print(f"\n  Event Text:\n  {event.event_text}")
        print(f"\n  Summary:\n  {event.summary[:500]}...")
    else:
        print("✗ No suitable event found")


if __name__ == "__main__":
    test_fact_checker()
