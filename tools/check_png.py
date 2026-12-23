# /// script
# requires-python = ">=3.10"
# dependencies = ["pypng==0.20220715.0"]
# ///
"""Run with uv run tools/check_png.py. Builds only the public decoder and a temporary entry."""

import io
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

import png

ROOT = Path(__file__).resolve().parents[1]
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(name, payload=b""):
    return (struct.pack(">I", len(payload)) + name + payload
            + struct.pack(">I", zlib.crc32(name + payload)))


def header(w, h, depth=8, color=6, interlace=0):
    return SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, color, 0, 0, interlace))


END = chunk(b"IEND")


def image(w, h, rows):
    return header(w, h) + chunk(b"IDAT", zlib.compress(rows)) + END


def reference(data):
    w, h, rows, info = png.Reader(bytes=data).asRGBA()
    maximum = 2 ** info["bitdepth"] - 1
    return w, h, bytes(round(v * 255 / maximum) for row in rows for v in row)


def variants():
    for interlace in (False, True):
        for mode, depths in {
            "L": (1, 2, 4, 8, 16), "P": (1, 2, 4, 8),
            "LA": (8, 16), "RGB": (8, 16), "RGBA": (8, 16),
        }.items():
            for depth in depths:
                w, h = 17, 13
                options = dict(greyscale=mode.startswith("L"), alpha="A" in mode)
                if mode == "P":
                    colors = [(15, 49, 78, 0), (241, 22, 20, 128)]
                    colors.extend((i, 255 - i, 45) for i in range(2, 2**depth))
                    options = dict(palette=colors)
                if mode in ("L", "RGB"):
                    options["transparent"] = 0 if mode == "L" else (0, 1, 2)
                rows = [[(x + y * 71 + y * x * 47) % (2**depth) for x in range(w * len(mode))]
                        for y in range(h)]
                if depth == 16:
                    rows[-1][:6] = [129, 255, 65280, 65406, 65407, 65535]
                out = io.BytesIO()
                png.Writer(w, h, bitdepth=depth, interlace=interlace, **options).write(out, rows)
                yield f"{mode}{depth} interlace={interlace}", out.getvalue()


def run_checks(tmp):
    for name in ("package.blood", "model.blood", "png.blood"):
        shutil.copy(ROOT / name, tmp)
    shutil.copy(ROOT / "tests/png/driver.txt", tmp / "main.blood")
    exe = tmp / "decode"
    subprocess.run(["blood", "build", "-o", exe], cwd=tmp, check=True)

    def run(data, mode):
        src, dst = tmp / "input", tmp / "output"
        src.write_bytes(data)
        dst.unlink(missing_ok=True)
        result = subprocess.run([exe, mode, src, dst], cwd=tmp, check=True, capture_output=True, timeout=15)
        return result.stdout, result.stderr, dst.read_bytes() if dst.exists() else None

    def valid(name, data, mode="default", witness=None):
        w, h, expected = reference(data)
        if witness is not None:
            assert expected == witness, (name, "independent reader failed hand witness")
        dimensions, error, pixels = run(data, mode)
        assert not error and dimensions == f"{w} {h}\n".encode(), (name, dimensions, error)
        assert pixels == expected, (name, "RGBA mismatch")

    def invalid(name, data, diagnostic, mode="default"):
        dimensions, error, pixels = run(data, mode)
        assert not dimensions and pixels is None and diagnostic in error, (name, dimensions, error)

    all_bytes = bytes(range(256))
    for _ in range(2):
        _, error, result = run(all_bytes, "copy")
        assert not error and result == bytes(range(256))
        all_bytes = result

    for name, data in variants():
        valid(name, data)

    wide = header(1, 1, 16) + chunk(b"IDAT", zlib.compress(
        struct.pack(">BHHHH", 0, 129, 255, 65280, 65406))) + END
    valid("nearest", wide, witness=bytes([1, 1, 254, 254]))
    key = struct.pack(">HHH", 100, 200, 300)
    rgb = header(2, 1, 16, 2) + chunk(b"tRNS", key) + chunk(
        b"IDAT", zlib.compress(b"\0" + key + struct.pack(">HHH", 101, 200, 300))) + END
    valid("compare before rounding", rgb, witness=bytes([0, 1, 1, 0, 0, 1, 1, 255]))

    raw = b"".join(bytes([kind]) + bytes((i * 53 + kind * 77) % 256 for i in range(40))
                   for kind in (4, 0, 1, 2, 3, 4))
    stream = zlib.compress(raw)
    parts = b"".join(chunk(b"IDAT", bytes([v])) for v in stream)
    gamma = chunk(b"gAMA", struct.pack(">I", 45455))
    filtered = header(10, 6) + gamma + parts + END
    valid("filters and split IDAT", filtered)

    for w, h in ((1, 1), (1, 8), (8, 1), (3, 5)):
        out = io.BytesIO()
        png.Writer(w, h, greyscale=True, bitdepth=2, interlace=True).write(
            out, [[(x + y) % 4 for x in range(w)] for y in range(h)])
        valid(f"empty passes {w}x{h}", out.getvalue())

    exact = bytes(32100)
    valid("exact budget", image(80, 100, exact), "small")
    invalid("axis", image(101, 1, bytes(405)), b"dimensions", "small")
    invalid("area", image(81, 100, bytes(32500)), b"dimensions", "small")
    invalid("scanlines", header(80, 100, 16), b"scanline", "small")
    invalid("Adam7 scanlines", header(80, 100, interlace=1), b"scanline", "small")
    invalid("extra inflated byte", image(80, 100, exact + b"x"), b"expansion", "small")
    invalid("short inflation", image(80, 100, exact[:-1]), b"Truncated", "small")
    invalid("input cap", bytes(64 * 2**20 + 1), b"64 MiB")
    invalid("overlarge", header(0xffffffff, 0xffffffff), b"dimensions")
    # The full 4096² canvas now fits. A header alone must reach the payload check.
    invalid("production area", header(4096, 4096, 16, interlace=1), b"missing IEND")
    invalid("over production area", header(4097, 4096), b"dimensions")
    invalid("production axis", header(4097, 1), b"dimensions")
    invalid("compressed bomb", image(1, 1, bytes(2**24)), b"expansion")
    invalid("truncation", filtered[:-1], b"Truncated")
    invalid("short header", SIGNATURE, b"Truncated")
    invalid("signature", b"bad png!", b"signature")
    for index in (29, 44, 60, len(filtered) - 1):
        damaged = bytearray(filtered)
        damaged[index] ^= 1
        invalid(f"CRC at {index}", damaged, b"CRC")
    invalid("Adler", header(10, 6) + chunk(b"IDAT", stream[:-1] + bytes([stream[-1] ^ 1])) + END,
            b"checksum")
    invalid("extra stream", header(10, 6) + chunk(b"IDAT", stream * 2) + END, b"zlib")
    invalid("oversize chunk", header(1, 1) + bytes([255]) * 16, b"Truncated")
    invalid("invalid filter", image(1, 1, b"\x05abcd"), b"filter")
    invalid("unknown critical", header(1, 1) + chunk(b"FAIL") + END, b"critical")
    invalid("palette range", header(1, 1, 1, 3) + chunk(b"PLTE", b"abc")
            + chunk(b"IDAT", zlib.compress(b"\0\x80")) + END, b"index")
    invalid("missing palette", header(1, 1, 1, 3) + chunk(b"IDAT") + END, b"palette")
    invalid("misplaced tRNS", header(1, 1) + chunk(b"tRNS", b"aa") + END, b"transparency")
    print(f"PASS: binary I/O, RGBA against PyPNG {png.__version__}, rounding, limits and corrupt inputs")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmpdir:
        run_checks(Path(tmpdir))
