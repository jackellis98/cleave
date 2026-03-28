"""
Entry point for the closet video segmentor.

Usage:
    python main.py --video data/raw/clothes_test_01.MOV
    python main.py --video data/raw/clothes_test_01.MOV --threshold 8.0
"""

import argparse
from src.pipeline import run


def parse_args():
    parser = argparse.ArgumentParser(description="Extract individual clothing items from a video.")
    parser.add_argument(
        "--video",
        required=True,
        help="Path to the input video file",
    )
    parser.add_argument(
        "--output",
        default="data/output",
        help="Directory to save output PNGs (default: data/output)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Motion threshold for pause detection (default: auto-calibrated)",
    )
    parser.add_argument(
        "--min-pause",
        type=float,
        default=0.5,
        help="Minimum pause duration in seconds (default: 0.5)",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=None,
        help="Expected number of clothing items. Selects the N best pauses.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Save all candidate pause frames as JPEGs for inspection (no rembg).",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Tier 2: review auto-detected frames and correct before segmentation.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run(
        video_path=args.video,
        output_dir=args.output,
        motion_threshold=args.threshold,
        min_pause_seconds=args.min_pause,
        count=args.count,
        debug=args.debug,
        interactive=args.interactive,
    )
