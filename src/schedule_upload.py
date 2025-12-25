#!/usr/bin/env python3
"""
Schedule and Upload Video Script
=================================
Lists today's videos, lets you choose one (or auto-picks if only one),
schedules it for upload at a suitable time, and uploads it in the background.

Usage:
    python src/schedule_upload.py
"""

import sys
import json
import asyncio
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List

import pytz

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.web.config import get_config
from src.web.database import get_db
from src.web.services.file_video_manager import FileVideoManager
from src.web.services.youtube_uploader import YouTubeUploader


class VideoScheduler:
    """Handles video selection, scheduling, and upload."""

    def __init__(self):
        self.config = get_config()
        self.db = get_db()
        self.file_manager = FileVideoManager()
        self.uploader = YouTubeUploader(self.db)
        self.tz = pytz.timezone(self.config.scheduler.timezone)

    def get_todays_videos(self) -> List[Dict[str, Any]]:
        """Get all videos from today's output folder."""
        return self.file_manager.get_todays_videos()

    def display_videos(self, videos: List[Dict[str, Any]]) -> None:
        """Display video list in a nice format."""
        print("\n" + "=" * 60)
        print("📹 TODAY'S VIDEOS")
        print("=" * 60)

        for i, video in enumerate(videos, 1):
            status_emoji = {
                "pending": "⏳",
                "scheduled": "📅",
                "uploaded": "✅",
                "rejected": "❌",
            }.get(video["status"], "❓")

            duration = video.get("duration_seconds", "?")
            print(f"\n  [{i}] {video['title']}")
            print(f"      {status_emoji} Status: {video['status'].upper()}")
            print(f"      ⏱️  Duration: {duration}s")
            if video.get("uploaded"):
                print(f"      🔗 YouTube: {video.get('youtube_url', 'N/A')}")

        print("\n" + "-" * 60)

    def choose_video(self, videos: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Let user choose a video or auto-pick if only one."""
        # Filter out already uploaded videos
        uploadable = [v for v in videos if not v.get("uploaded") and v["status"] != "uploaded"]

        if not uploadable:
            print("\n❌ No uploadable videos found. All videos are either uploaded or rejected.")
            return None

        if len(uploadable) == 1:
            video = uploadable[0]
            print(f"\n✨ Auto-selecting the only available video: {video['title']}")
            return video

        # Display choices
        print("\n📋 Available videos to upload:")
        for i, video in enumerate(uploadable, 1):
            duration = video.get("duration_seconds", "?")
            print(f"  [{i}] {video['title']} ({duration}s)")

        print(f"\n  [0] Cancel")

        # Get user choice
        while True:
            try:
                choice = input("\n👉 Enter your choice (number): ").strip()

                if choice == "0":
                    print("\n❌ Cancelled.")
                    return None

                idx = int(choice) - 1
                if 0 <= idx < len(uploadable):
                    return uploadable[idx]
                else:
                    print(f"⚠️  Please enter a number between 1 and {len(uploadable)}")
            except ValueError:
                print("⚠️  Please enter a valid number")
            except KeyboardInterrupt:
                print("\n\n❌ Cancelled.")
                return None

    def get_optimal_upload_time(self) -> datetime:
        """
        Calculate optimal upload time for YouTube Shorts.
        Best times: 5 PM - 8 PM local time for engagement.
        """
        now = datetime.now(self.tz)

        # Upload window: 5 PM to 8 PM
        start_hour = 17  # 5 PM
        end_hour = 20    # 8 PM

        # If current time is before the window, schedule for today
        if now.hour < start_hour:
            # Schedule for random time in window today
            random_hour = random.randint(start_hour, end_hour - 1)
            random_minute = random.randint(0, 59)
            upload_time = now.replace(hour=random_hour, minute=random_minute, second=0, microsecond=0)
        elif now.hour < end_hour:
            # We're in the window - schedule for 2-5 minutes from now
            minutes_ahead = random.randint(2, 5)
            upload_time = now + timedelta(minutes=minutes_ahead)
            upload_time = upload_time.replace(second=0, microsecond=0)
        else:
            # Past the window - schedule for tomorrow
            tomorrow = now + timedelta(days=1)
            random_hour = random.randint(start_hour, end_hour - 1)
            random_minute = random.randint(0, 59)
            upload_time = tomorrow.replace(hour=random_hour, minute=random_minute, second=0, microsecond=0)

        return upload_time

    def schedule_video(self, video: Dict[str, Any], upload_time: datetime) -> bool:
        """Mark the video as scheduled in the JSON file."""
        try:
            updated = self.file_manager.mark_as_scheduled(video["id"], upload_time)
            return updated is not None
        except Exception as e:
            print(f"❌ Error scheduling video: {e}")
            return False

    async def upload_video(self, video: Dict[str, Any]) -> bool:
        """Upload the video to YouTube."""
        try:
            # Check YouTube connection
            if not self.uploader.is_connected():
                print("\n❌ YouTube is not connected!")
                print("   Please connect your YouTube account via the web dashboard first.")
                print("   Run: python src/run_web.py")
                print("   Then go to Settings > Connect YouTube")
                return False

            # Get connection status
            status = self.uploader.get_connection_status()
            print(f"\n📺 YouTube Channel: {status.get('channel_name', 'Unknown')}")

            # Prepare video path
            video_path = Path(video["video_path"])
            if not video_path.exists():
                print(f"\n❌ Video file not found: {video_path}")
                return False

            print(f"\n📤 Starting upload: {video['title']}")
            print(f"   File: {video_path.name}")
            print(f"   Size: {video_path.stat().st_size / (1024*1024):.1f} MB")

            # Perform upload
            result = await self.uploader.upload_video(video["id"])

            if result:
                print(f"\n✅ Upload successful!")
                print(f"   🔗 YouTube URL: {result['youtube_url']}")
                print(f"   📹 Video ID: {result['youtube_video_id']}")
                return True
            else:
                print("\n❌ Upload failed - no result returned")
                return False

        except Exception as e:
            print(f"\n❌ Upload failed: {e}")
            return False

    async def wait_and_upload(self, video: Dict[str, Any], upload_time: datetime) -> bool:
        """Wait until scheduled time and then upload."""
        now = datetime.now(self.tz)
        wait_seconds = (upload_time - now).total_seconds()

        if wait_seconds > 0:
            print(f"\n⏰ Scheduled for: {upload_time.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            print(f"   Waiting {int(wait_seconds / 60)} minutes...")
            print(f"\n💡 The upload will happen automatically. Keep this window open.")
            print("   Press Ctrl+C to cancel.\n")

            # Wait with progress updates
            try:
                while wait_seconds > 0:
                    mins_left = int(wait_seconds / 60)
                    secs_left = int(wait_seconds % 60)

                    if mins_left > 0:
                        print(f"\r   ⏳ {mins_left}m {secs_left}s remaining...    ", end="", flush=True)
                    else:
                        print(f"\r   ⏳ {secs_left}s remaining...    ", end="", flush=True)

                    await asyncio.sleep(min(10, wait_seconds))  # Update every 10 seconds
                    now = datetime.now(self.tz)
                    wait_seconds = (upload_time - now).total_seconds()

                print("\r   ✅ Upload time reached!              ")

            except KeyboardInterrupt:
                print("\n\n❌ Upload cancelled by user.")
                return False

        # Time to upload!
        return await self.upload_video(video)


async def main():
    """Main entry point."""
    print("\n" + "=" * 60)
    print("🚀 CHRONOUS VIDEO UPLOADER")
    print("=" * 60)

    scheduler = VideoScheduler()

    # Get today's videos
    videos = scheduler.get_todays_videos()

    if not videos:
        print("\n❌ No videos found in today's output folder.")
        print(f"   Looking in: {scheduler.file_manager.output_dir}")
        print("\n💡 Generate a video first using: python src/main.py")
        return

    # Display all videos
    scheduler.display_videos(videos)

    # Let user choose
    video = scheduler.choose_video(videos)

    if not video:
        return

    print(f"\n✅ Selected: {video['title']}")

    # Get optimal upload time
    upload_time = scheduler.get_optimal_upload_time()

    # Ask for confirmation or custom time
    print(f"\n📅 Suggested upload time: {upload_time.strftime('%Y-%m-%d %H:%M %Z')}")
    print("\n  [1] Use this time (recommended)")
    print("  [2] Upload now")
    print("  [3] Enter custom time")
    print("  [0] Cancel")

    try:
        choice = input("\n👉 Your choice: ").strip()

        if choice == "0":
            print("\n❌ Cancelled.")
            return
        elif choice == "2":
            upload_time = datetime.now(scheduler.tz) + timedelta(seconds=5)
            print("\n⚡ Uploading immediately...")
        elif choice == "3":
            time_str = input("   Enter time (HH:MM, 24h format): ").strip()
            try:
                hour, minute = map(int, time_str.split(":"))
                now = datetime.now(scheduler.tz)
                upload_time = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if upload_time <= now:
                    upload_time += timedelta(days=1)
                print(f"\n📅 Scheduled for: {upload_time.strftime('%Y-%m-%d %H:%M %Z')}")
            except ValueError:
                print("⚠️  Invalid time format. Using suggested time.")
        # choice == "1" or default: use suggested time

    except KeyboardInterrupt:
        print("\n\n❌ Cancelled.")
        return

    # Schedule the video
    if not scheduler.schedule_video(video, upload_time):
        print("\n⚠️  Warning: Could not update JSON file, but continuing with upload...")

    # Wait and upload
    success = await scheduler.wait_and_upload(video, upload_time)

    if success:
        print("\n" + "=" * 60)
        print("🎉 VIDEO UPLOADED SUCCESSFULLY!")
        print("=" * 60)
    else:
        print("\n" + "=" * 60)
        print("❌ UPLOAD FAILED")
        print("=" * 60)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n👋 Goodbye!")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        raise
