#!/usr/bin/env python3
"""Scriptable autonomous app demo (no server required).

Examples:
  # Dry run: inventory + moat + shot list only
  uv run python scripts/app_demo.py --plan-only --base-url http://127.0.0.1:5111

  # Full narrated demo of the running Thuon instance
  uv run python scripts/app_demo.py --goal "Show what makes Thuon different" \
      --base-url http://127.0.0.1:5111 --max-scenes 5 --tts-engine say

Prints a JSON summary (file paths, scenes, moat) to stdout.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'thuon_platform'))

from capabilities.app_demo import AppDemo  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Autonomous narrated app demo (Sidekick-class, native engine)')
    parser.add_argument('--goal', default='', help='What the demo should prove')
    parser.add_argument('--base-url', default='http://127.0.0.1:5111', help='Running app base URL to record')
    parser.add_argument('--max-scenes', type=int, default=5, help='Scene count (2-10)')
    parser.add_argument('--tts-engine', default='', help='edge-tts|gtts|pyttsx3|say|espeak-ng|espeak (auto-detected if empty)')
    parser.add_argument('--voice', default='', help='TTS voice name (engine-dependent)')
    parser.add_argument('--project-id', default='', help='Save the guide artifact into this project')
    parser.add_argument('--duration-s', type=float, default=7, help='Seconds per recorded scene')
    parser.add_argument('--plan-only', action='store_true', help='Explore + moat + plan only; record nothing')
    args = parser.parse_args(argv)

    demo = AppDemo()
    if args.plan_only:
        result = demo.plan(goal=args.goal, base_url=args.base_url, max_scenes=args.max_scenes)
    else:
        result = demo.execute(goal=args.goal, base_url=args.base_url, max_scenes=args.max_scenes,
                              project_id=args.project_id, voice=args.voice,
                              duration_s=args.duration_s, tts_engine=args.tts_engine)
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get('status') == 'success' else 1


if __name__ == '__main__':
    sys.exit(main())
