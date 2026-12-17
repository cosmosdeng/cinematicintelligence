import json
import sys
import time

import ffmpeg
import numpy as np
import omnishotcut


def _decode_video_compat(path, width, height):
    """ffmpeg 9 removed -vsync; use -fps_mode passthrough instead."""
    stream, _ = (
        ffmpeg.input(path)
        .output("pipe:", format="rawvideo", pix_fmt="rgb24", s=f"{width}x{height}", fps_mode="passthrough")
        .run(capture_stdout=True, capture_stderr=True)
    )
    return np.frombuffer(stream, np.uint8).reshape(-1, height, width, 3)


def main() -> None:
    video, checkpoint, output = sys.argv[1:4]
    mode = sys.argv[4] if len(sys.argv) > 4 else "clean_shot"
    overlap = int(sys.argv[5]) if len(sys.argv) > 5 else 10
    omnishotcut._decode_video = _decode_video_compat
    model = omnishotcut.load(checkpoint)
    started = time.time()
    ranges = model.inference(video, mode=mode, overlap=overlap)
    elapsed = time.time() - started

    serializable = [[int(boundary) for boundary in shot_range] for shot_range in ranges]
    result = {
        "video": video,
        "model": "uva-cv-lab/OmniShotCut_v1.5",
        "mode": mode,
        "overlap": overlap,
        "inference_seconds": round(elapsed, 3),
        "ranges": serializable,
    }
    with open(output, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    print(f"shots={len(serializable)} seconds={elapsed:.2f}")
    print(serializable[:20])


if __name__ == "__main__":
    main()
