#!/usr/bin/env python3
"""
Upload Latest Video Script
==========================
Finds the most recently created video from the output folder and uploads it to YouTube.
All video metadata is read from the accompanying JSON file.

Usage:
    python src/upload_latest.py                     # Upload latest video from any folder
    python src/upload_latest.py --folder 2025-12-20 # Upload latest from specific date folder
"""

import sys
import json
import asyncio
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

from src.web.config import get_config
from src.web.database import get_db


def get_youtube_credentials() -> Optional[Credentials]:
    """Get YouTube OAuth credentials from database."""
    db = get_db()
    tokens = db.get_youtube_tokens()

    if not tokens:
        return None

    credentials = Credentials(
        token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_uri=tokens["token_uri"],
        client_id=tokens["client_id"],
        client_secret=tokens["client_secret"],
        scopes=tokens["scopes"],
    )

    # Refresh if expired
    if credentials.expired and credentials.refresh_token:
        from google.auth.transport.requests import Request
        credentials.refresh(Request())

        # Save updated tokens
        db.save_youtube_tokens({
            "access_token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "token_uri": credentials.token_uri,
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "scopes": list(credentials.scopes),
            "expiry": credentials.expiry.isoformat() if credentials.expiry else None,
        })

    return credentials


def find_latest_video(folder_name: Optional[str] = None) -> Optional[Tuple[Path, Path, Dict[str, Any]]]:
    """
    Find the most recently created video from the output folder.

    Args:
        folder_name: Optional specific folder name (e.g., "2025-12-20") to search in.
                    If None, searches all folders.

    Returns:
        Tuple of (video_path, json_path, metadata) or None if not found
    """
    config = get_config()
    output_dir = config.output_dir

    if not output_dir.exists():
        print(f"❌ Output directory not found: {output_dir}")
        return None

    # Find all JSON files in date folders
    all_videos = []

    # Determine which folders to search
    if folder_name:
        # Search only in the specified folder
        date_folder = output_dir / folder_name
        if not date_folder.exists():
            print(f"❌ Folder not found: {date_folder}")
            return None
        folders_to_search = [date_folder]
        print(f"   🔍 Searching in folder: {folder_name}")
    else:
        # Search all folders
        folders_to_search = [f for f in output_dir.iterdir() if f.is_dir() and not f.name.startswith(".")]
        print(f"   🔍 Searching in all folders ({len(folders_to_search)} total)")

    for date_folder in folders_to_search:
        for json_file in date_folder.glob("*.json"):
            video_file = json_file.with_suffix(".mp4")

            if not video_file.exists():
                continue

            try:
                with open(json_file, "r") as f:
                    metadata = json.load(f)

                # Get creation time from metadata or file
                generated_at = metadata.get("generated_at")
                if generated_at:
                    try:
                        created_time = datetime.fromisoformat(generated_at)
                    except ValueError:
                        created_time = datetime.fromtimestamp(json_file.stat().st_mtime)
                else:
                    created_time = datetime.fromtimestamp(json_file.stat().st_mtime)

                all_videos.append((video_file, json_file, metadata, created_time))

            except Exception as e:
                print(f"⚠️  Error reading {json_file}: {e}")
                continue

    if not all_videos:
        if folder_name:
            print(f"❌ No videos found in folder: {folder_name}")
        else:
            print("❌ No videos found in output folder")
        return None

    # Sort by creation time (newest first)
    all_videos.sort(key=lambda x: x[3], reverse=True)

    # Return the newest video
    newest = all_videos[0]
    return newest[0], newest[1], newest[2]


def update_json_after_upload(json_path: Path, youtube_video_id: str, youtube_url: str) -> None:
    """Update the JSON file with upload information."""
    try:
        with open(json_path, "r") as f:
            metadata = json.load(f)

        metadata["uploaded"] = True
        metadata["youtube_video_id"] = youtube_video_id
        metadata["youtube_url"] = youtube_url
        metadata["uploaded_at"] = datetime.utcnow().isoformat()

        with open(json_path, "w") as f:
            json.dump(metadata, f, indent=2)

        print(f"✅ Updated JSON file with upload info")

    except Exception as e:
        print(f"⚠️  Warning: Could not update JSON file: {e}")


def upload_to_youtube(video_path: Path, metadata: Dict[str, Any], credentials: Credentials) -> Optional[Dict[str, str]]:
    """
    Upload video to YouTube.

    Returns:
        Dict with youtube_video_id and youtube_url, or None on failure
    """
    youtube = build("youtube", "v3", credentials=credentials)

    # Prepare video metadata
    body = {
        "snippet": {
            "title": metadata.get("title", video_path.stem),
            "description": metadata.get("description", ""),
            "tags": metadata.get("tags", []),
            "categoryId": metadata.get("category", "27"),  # 27 = Education
        },
        "status": {
            "privacyStatus": metadata.get("privacy", "public"),
            "selfDeclaredMadeForKids": False,
        },
    }

    # Create media upload
    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        resumable=True,
    )

    try:
        print(f"\n📤 Uploading: {metadata.get('title', video_path.name)}")
        print(f"   File: {video_path.name}")
        print(f"   Size: {video_path.stat().st_size / (1024*1024):.1f} MB")
        print()

        # Execute upload
        request = youtube.videos().insert(
            part=",".join(body.keys()),
            body=body,
            media_body=media,
        )

        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                progress = int(status.progress() * 100)
                print(f"\r   📊 Upload progress: {progress}%", end="", flush=True)

        print(f"\r   📊 Upload progress: 100%")

        youtube_video_id = response["id"]
        youtube_url = f"https://www.youtube.com/shorts/{youtube_video_id}"

        return {
            "youtube_video_id": youtube_video_id,
            "youtube_url": youtube_url,
        }

    except HttpError as e:
        error_content = json.loads(e.content.decode())
        error_msg = error_content.get("error", {}).get("message", str(e))
        print(f"\n❌ YouTube API Error: {error_msg}")
        return None
    except Exception as e:
        print(f"\n❌ Upload failed: {e}")
        return None


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Upload latest video to YouTube",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/upload_latest.py                     Upload latest video from any folder
  python src/upload_latest.py --folder 2025-12-20 Upload latest from specific date folder
        """,
    )

    parser.add_argument(
        "--folder",
        type=str,
        help="Specific folder name to search in (e.g., '2025-12-20'). If not provided, searches all folders.",
    )

    args = parser.parse_args()

    print("\n" + "=" * 60)
    print("🚀 CHRONOUS - UPLOAD LATEST VIDEO")
    print("=" * 60)

    # Step 1: Check YouTube connection
    print("\n📺 Checking YouTube connection...")
    credentials = get_youtube_credentials()

    if not credentials:
        print("\n❌ YouTube is not connected!")
        print("   Please connect your YouTube account via the web dashboard first.")
        print("   Run: python src/run_web.py")
        print("   Then go to Settings > Connect YouTube")
        return

    # Get channel info
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        response = youtube.channels().list(part="snippet", mine=True).execute()

        if response.get("items"):
            channel_name = response["items"][0]["snippet"]["title"]
            print(f"   ✅ Connected as: {channel_name}")
        else:
            print("   ✅ Connected (channel info unavailable)")
    except Exception as e:
        print(f"   ⚠️  Connected but couldn't get channel info: {e}")

    # Step 2: Find latest video
    print("\n🔍 Finding latest video...")
    result = find_latest_video(args.folder)

    if not result:
        return

    video_path, json_path, metadata = result

    # Check if already uploaded
    if metadata.get("uploaded"):
        print(f"\n⚠️  This video has already been uploaded!")
        print(f"   Title: {metadata.get('title')}")
        print(f"   YouTube URL: {metadata.get('youtube_url', 'N/A')}")

        response = input("\n   Upload again anyway? (y/N): ").strip().lower()
        if response != "y":
            print("\n❌ Cancelled.")
            return

    # Display video info
    print(f"\n📹 Latest Video Found:")
    print(f"   Title: {metadata.get('title', 'Unknown')}")
    print(f"   Duration: {metadata.get('duration_seconds', '?')}s")
    print(f"   Generated: {metadata.get('generated_at', 'Unknown')[:19]}")
    print(f"   File: {video_path.name}")
    print(f"   Size: {video_path.stat().st_size / (1024*1024):.1f} MB")

    # Step 3: Confirm upload
    print("\n" + "-" * 60)
    response = input("👉 Upload this video to YouTube? (Y/n): ").strip().lower()

    if response == "n":
        print("\n❌ Cancelled.")
        return

    # Step 4: Upload
    result = upload_to_youtube(video_path, metadata, credentials)

    if result:
        # Update JSON file
        update_json_after_upload(json_path, result["youtube_video_id"], result["youtube_url"])

        print("\n" + "=" * 60)
        print("🎉 UPLOAD SUCCESSFUL!")
        print("=" * 60)
        print(f"\n   🔗 YouTube URL: {result['youtube_url']}")
        print(f"   📹 Video ID: {result['youtube_video_id']}")
        print("\n   Your video is now live on YouTube Shorts!")
    else:
        print("\n" + "=" * 60)
        print("❌ UPLOAD FAILED")
        print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Cancelled by user.")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        raise
