#!/usr/bin/env python3
"""
Chronous Web Dashboard Entry Point
==================================

Run the Chronous web dashboard server.

Usage:
    python src/run_web.py                    # Start server on default port 8000
    python src/run_web.py --port 8080        # Start on custom port
    python src/run_web.py --reload           # Enable auto-reload for development
    python src/run_web.py --host 0.0.0.0     # Bind to all interfaces

Environment Variables:
    SUPABASE_URL          - Supabase project URL (required)
    SUPABASE_KEY          - Supabase anon/service key (required)
    YOUTUBE_CLIENT_ID     - YouTube OAuth client ID (optional)
    YOUTUBE_CLIENT_SECRET - YouTube OAuth client secret (optional)
    YOUTUBE_REDIRECT_URI  - YouTube OAuth redirect URI (optional)
    WEB_HOST              - Server host (default: 0.0.0.0)
    WEB_PORT              - Server port (default: 8000)
    WEB_DEBUG             - Enable debug mode (default: false)
"""

import argparse
import sys
from pathlib import Path
import os
os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent))


def main():
    parser = argparse.ArgumentParser(
        description="Chronous Web Dashboard - Automated YouTube Shorts Management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python src/run_web.py                     # Start on localhost:8000
    python src/run_web.py --port 8080         # Custom port
    python src/run_web.py --reload            # Development mode with auto-reload
    python src/run_web.py --host 0.0.0.0      # Allow external connections
        """,
    )

    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0)",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to listen on (default: 8000)",
    )

    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable auto-reload for development",
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of worker processes (default: 1)",
    )

    args = parser.parse_args()

    # Import uvicorn here to avoid import errors if not installed
    try:
        import uvicorn
    except ImportError:
        print("Error: uvicorn not installed. Run: pip install uvicorn[standard]")
        sys.exit(1)

    # Validate environment variables
    try:
        from web.config import get_config
        config = get_config()
        print(f"Supabase URL: {config.supabase.url[:30]}...")
        print(f"YouTube OAuth: {'Configured' if config.youtube.is_configured else 'Not configured'}")
    except ValueError as e:
        print(f"Configuration Error: {e}")
        print("\nRequired environment variables:")
        print("  SUPABASE_URL  - Your Supabase project URL")
        print("  SUPABASE_KEY  - Your Supabase anon or service key")
        print("\nOptional environment variables:")
        print("  YOUTUBE_CLIENT_ID     - For YouTube uploads")
        print("  YOUTUBE_CLIENT_SECRET - For YouTube uploads")
        sys.exit(1)

    print(f"\n{'='*50}")
    print("CHRONOUS WEB DASHBOARD")
    print(f"{'='*50}")
    print(f"Server: http://{args.host}:{args.port}")
    print(f"Reload: {'Enabled' if args.reload else 'Disabled'}")
    print(f"Workers: {args.workers}")
    print(f"{'='*50}\n")

    # Run the server
    uvicorn.run(
        "web.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        workers=args.workers if not args.reload else 1,
        log_level="info",
    )


if __name__ == "__main__":
    main()
