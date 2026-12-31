"""Put a finished 1080x1920 video inside the brand story frame (assets/frame/story.png).

The frame PNG has one transparent rounded window (x 263-817, y 281-1283). The video is scaled
to cover that window and the frame is laid on top, so its rounded border hides the edges.
Audio is copied unchanged. Usage: python -m maqala.frame in.mp4 [out.mp4]  (in place if no out)
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

FRAME = Path(__file__).resolve().parent.parent / "assets" / "frame" / "story.png"
WIN_X, WIN_Y, WIN_W, WIN_H = 263, 281, 554, 1002


def apply(src: str, dst: str | None = None) -> str:
    """Frame src into dst (or replace src). Returns the output path. On any error the
    original video is left untouched, so a framing problem never costs a video."""
    if os.environ.get("STORY_FRAME", "false").lower() in ("0", "false", "no", "off") or not FRAME.exists():
        return src
    dst = dst or src
    w = WIN_H * 1080 // 1920 + 2                     # cover width (~565), centred over the window
    h = WIN_H + 2
    x, y = WIN_X - (w - WIN_W) // 2, WIN_Y - 1
    graph = (f"color=c=white:s=1080x1920:r=30[bg];[0:v]scale={w}:{h},setsar=1[v];"
             f"[bg][v]overlay={x}:{y}:shortest=1[b];[b][1:v]overlay=0:0,format=yuv420p[o]")
    fd, tmp = tempfile.mkstemp(suffix=".mp4", dir=str(Path(dst).resolve().parent)); os.close(fd)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", src, "-i", str(FRAME), "-filter_complex", graph,
           "-map", "[o]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
           "-c:a", "copy", "-movflags", "+faststart", tmp]
    try:
        subprocess.run(cmd, check=True)
        shutil.move(tmp, dst)
        return dst
    except Exception as e:                            # keep the unframed video rather than nothing
        print("frame: skipped:", e, file=sys.stderr)
        Path(tmp).unlink(missing_ok=True)
        return src


if __name__ == "__main__":
    print(apply(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
