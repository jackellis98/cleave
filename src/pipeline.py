"""
Orchestrates the full pipeline:
  1. Detect pause segments in the video
  2. Remove the background from each pause frame
  3. Save transparent PNGs to the output directory

Assumes each pause frame contains a single clothing item on a clean background.
"""

from pathlib import Path

import cv2

from .pause_detector import detect_pauses
from .segmentor import remove_background, save_transparent


def run(
    video_path: str,
    output_dir: str,
    motion_threshold: float = None,
    min_pause_seconds: float = 0.5,
    count: int = None,
    debug: bool = False,
) -> list[str]:
    """
    Run the full pipeline on a video.

    Args:
        video_path: Path to input video file.
        output_dir: Directory to write output PNGs.
        motion_threshold: Optional override for pause detection sensitivity.
        min_pause_seconds: Minimum pause duration to register as a new item.

    Returns:
        List of output file paths.
    """
    stem = Path(video_path).stem
    output_dir = Path(output_dir) / stem

    # Clear and recreate the output directory on each run
    if output_dir.exists():
        for f in output_dir.iterdir():
            f.unlink()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Detect pauses (pass count=None in debug mode to see all candidates)
    pauses, pause_frames = detect_pauses(
        video_path,
        motion_threshold=motion_threshold,
        min_pause_seconds=min_pause_seconds,
        count=None if debug else count,
    )

    if not pauses:
        print("No pauses detected. Try lowering motion_threshold.")
        return []

    # Debug mode: save all candidate frames as JPEGs so you can inspect them
    if debug:
        debug_dir = output_dir / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        print(f"\nDebug mode: saving {len(pauses)} candidate frame(s) to {debug_dir}/\n")
        for i, (pause, frame) in enumerate(zip(pauses, pause_frames), start=1):
            duration = pause.end_frame - pause.start_frame
            path = str(debug_dir / f"candidate_{i:02d}_frame{pause.representative_frame}_dur{duration}.jpg")
            cv2.imwrite(path, frame)
            print(f"  Candidate {i}: frame {pause.representative_frame}, duration {duration} frames → {path}")
        print("\nInspect these images to identify which are real clothing items.")
        return []

    print(f"\nProcessing {len(pauses)} clothing item(s)...\n")

    output_paths = []

    for i, (pause, frame) in enumerate(zip(pauses, pause_frames), start=1):
        print(f"Item {i}/{len(pauses)} (frame {pause.representative_frame})")

        # Step 2: Remove background from the full pause frame
        result = remove_background(frame)

        # Step 3: Save
        out_path = str(output_dir / f"{stem}_item_{i:02d}.png")
        save_transparent(result, out_path)
        output_paths.append(out_path)

    print(f"\nDone. {len(output_paths)} image(s) saved to {output_dir}/")
    return output_paths
