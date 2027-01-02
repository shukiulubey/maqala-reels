"""Duration and size of an mp4, read straight from its boxes (no ffmpeg needed).

Telegram does not measure videos that bots upload: without duration/width/height it shows
0:00 and a blank preview. Usage: python -m maqala.mp4meta file.mp4  ->  "38 1080 1920"
"""
import struct
import sys


def _boxes(f, end):
    while f.tell() + 8 <= end:
        start = f.tell()
        size, kind = struct.unpack(">I4s", f.read(8))
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
        elif size == 0:
            size = end - start
        yield kind, start, start + size
        f.seek(start + size)


def meta(path: str) -> tuple[int, int, int]:
    dur, w, h = 0, 0, 0
    with open(path, "rb") as f:
        f.seek(0, 2); total = f.tell(); f.seek(0)
        for kind, a, b in _boxes(f, total):
            if kind != b"moov":
                continue
            f.seek(a + 8)
            for k2, a2, b2 in _boxes(f, b):
                if k2 == b"mvhd":
                    f.seek(a2 + 8); ver = f.read(1)[0]; f.read(3)
                    if ver == 1:
                        f.read(16); scale, d = struct.unpack(">IQ", f.read(12))
                    else:
                        f.read(8); scale, d = struct.unpack(">II", f.read(8))
                    dur = round(d / scale) if scale else 0
                elif k2 == b"trak":
                    f.seek(a2 + 8)
                    for k3, a3, b3 in _boxes(f, b2):
                        if k3 == b"tkhd":
                            f.seek(b3 - 8)
                            tw, th = struct.unpack(">II", f.read(8))
                            if tw >> 16 and not w:
                                w, h = tw >> 16, th >> 16
                f.seek(b2)
            break
    return dur, w, h


if __name__ == "__main__":
    print(*meta(sys.argv[1]))
