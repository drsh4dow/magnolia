# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==13.0.0", "pyembroidery==1.5.1", "numpy==2.5.5", "scipy==1.18.1"]
# ///
"""uv run tools/acceptance.py [./magnolia] or --fixtures for source-only checks."""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pyembroidery as emb
from artwork import ART, bird, character, draw, flower
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = ART.parents[1]
MARKS = json.loads((ART / "marks.json").read_text())
BARE = -1

# Read the public plan before either writer runs. This entry exists only in a scratch package.
PROBE = r"""namespace magnolia

pub fn main() -> u8 needs { std.sys.Env, std.sys.Fs, std.sys.Stdio } {
    try {
        let args = std.os.args()
        let data = std.sys.Fs.read(args[0])?
        let image = decode_png(data, DecodeLimits {})?
        let design = trace(image)?
        if args[0].ends_with("/fringe.png") && design.samples[29 * 100 + 50] != 0x7f7f7f {
            fail Error { message: "Expected 50% black over white in the fringe" }
        }
        if args.len() == 4 {
            let i = select(design, std.num.parse_u64(args[2]) ?? 0, std.num.parse_u64(args[3]) ?? 0)?
            design.regions[i].direction = .Horizontal
            for size in 1..=2 {
                let edited = plan(design, 40.0 * size.to_f64())?
                let rows = 0u64
                let at = Point { x: 0, y: 0 }
                let step = 2.5 * size.to_f64()
                for e in edited.events {
                    match e {
                        .Jump(p) => at = p,
                        .Sew(p) => {
                            let x = (at.x + p.x).to_f64() / (2.0 * step)
                            let y = (at.y + p.y).to_f64() / (2.0 * step)
                            if x > 30.0 && x < 56.0 && y > 59.0 && y < 66.0 {
                                if at.y != p.y { fail Error { message: "non-horizontal row in edited petal" } }
                                if at.x != p.x { rows += 1 }
                            }
                            at = p
                        },
                        _ => {},
                    }
                }
                if rows == 0 { fail Error { message: "empty edited petal" } }
            }
            return 0
        }
        let result = plan(design, std.num.parse_f64(args[1]) ?? 0.0)?
        validate_movements(result, 10.0)?
        let text = "${result.width} ${result.height} ${result.initial}\n"
        for event in result.events {
            match event {
                .Sew(p) => text.push("S ${p.x} ${p.y}\n"),
                .Jump(p) => text.push("J ${p.x} ${p.y}\n"),
                .Trim => text.push("T\n"),
                .Change(rgb) => text.push("C $rgb\n"),
                .End => text.push("E\n"),
            }
        }
        std.sys.Stdio.write_out(text)?
        0
    } catch {
        Error { message } => { std.sys.Stdio.eprintln(message); 1 },
        std.sys.IoError { kind, .. } => { std.sys.Stdio.eprintln(kind.message()); 1 },
    }
}
"""


def build_probe(folder):
    folder.mkdir()
    for src in ROOT.glob("*.blood"):
        if src.is_file() and src.name != "main.blood":
            shutil.copy(src, folder)
    (folder / "main.blood").write_text(PROBE)
    subprocess.run(["blood", "build", "-o", "probe"], cwd=folder, check=True)
    return folder / "probe"


def plan(probe, src, mm):
    header, *lines = subprocess.check_output(
        [probe, src, str(mm)], text=True
    ).splitlines()
    width, height, initial = map(int, header.split())
    with Image.open(src) as image:
        assert (width, height) == (10 * mm, round(10 * mm * image.height / image.width))
    events = [(line[0], *map(int, line.split()[1:])) for line in lines]
    assert events[-1] == ("E",) and any(kind == "S" for kind, *_ in events)
    for kind, *point in events:
        if kind in ("S", "J"):
            assert 0 <= point[0] <= width and 0 <= point[1] <= height, point
    return (height * 2, width * 2), initial, events


def sidecar(path):
    return Path(f"{path}.threads.txt")


def decode(path):
    data = path.read_bytes()
    dst = path.suffix == ".dst"
    if dst:
        threads = sidecar(path).read_bytes()
        assert re.fullmatch(rb"(#[0-9A-F]{6}\n)+", threads), threads
        colors = [int(s[1:], 16) for s in threads.splitlines()]
        assert len(data) % 3 == 512 % 3 and data.endswith(b"\0\0\xf3")
        # Keep stationary jumps. The default reader infers trims from long travel.
        pattern = emb.read(str(path), settings={"trim_at": None, "clipping": False})
        assert len(pattern.stitches) == (len(data) - 512) // 3
    else:
        assert data[:8] == b"#PES0060"
        block = int.from_bytes(data[8:12], "little") + 512
        length = int.from_bytes(data[block + 2 : block + 5], "little")
        assert data[block + length - 1 : block + length] == b"\xff", path
        pattern = emb.read(str(path))
        colors = [thread.color & 0xFFFFFF for thread in pattern.threadlist]
    events = []
    thread = skip_until = 0
    x = y = 0
    for i, (u, v, kind) in enumerate(pattern.stitches):
        if dst:
            record = data[512 + 3 * i : 515 + 3 * i]
            assert max(abs(u - x), abs(v - y)) <= 121
            if i < skip_until:
                continue
            if record == b"\0\0\x83" and data[512 + 3 * i : 521 + 3 * i] == record * 3:
                events.append(("T",))
                skip_until = i + 3
                continue
        if kind in (emb.STITCH, emb.JUMP):
            events.append(("S" if kind == emb.STITCH else "J", u, v))
        else:
            assert (u, v) == (x, y)
            if kind == emb.COLOR_CHANGE:
                thread += 1
                events.append(("C", colors[thread]))
            elif kind == emb.TRIM:
                events.append(("T",))
            else:
                assert kind == emb.END, kind
                events.append(("E",))
        x, y = u, v
    assert thread + 1 == len(colors)
    return colors[0], events


def compare(path, initial, planned):
    first, raw = decode(path)
    assert first == initial, (path, first, initial)
    events = []
    x = y = i = 0
    for event in planned:
        if path.suffix == ".dst" and event[0] == "J":
            # Round relative to the start, with half-grid ties away from zero.
            _, end_x, end_y = event
            dx, dy = end_x - x, end_y - y
            n = max(1, (max(abs(dx), abs(dy)) + 120) // 121)
            for j in range(1, n):
                assert i < len(raw) and raw[i][0] == "J", (
                    path,
                    i,
                    raw[i : i + 1],
                    event,
                )
                _, u, v = raw[i]
                for distance, delta in ((u - x, dx), (v - y, dy)):
                    error = 2 * abs(n * distance - j * delta)
                    assert error < n or (
                        error == n and abs(n * distance) > abs(j * delta)
                    ), raw[i]
                i += 1
        assert i < len(raw) and raw[i] == event, (path, i, raw[i : i + 1], event)
        events.append(raw[i])
        if event[0] in ("S", "J"):
            _, x, y = event
        i += 1
    assert i == len(raw), (path, raw[i : i + 3])
    return first, events


def segments(initial, events):
    color = initial
    x = y = 0
    for kind, *args in events:
        if kind == "C":
            (color,) = args
        elif kind in ("S", "J"):
            if kind == "S":
                yield x, y, *args, color
            x, y = args


def render(shape, stream):
    # A pixel center is covered iff its distance to the finite segment is <= 2 px.
    pixels = np.full(shape, BARE, np.int32)
    for x, y, u, v, rgb in segments(*stream):
        left, top = max(0, 2 * min(x, u) - 2), max(0, 2 * min(y, v) - 2)
        view = pixels[top : 2 * max(y, v) + 2, left : 2 * max(x, u) + 2]
        yy, xx = np.ogrid[: view.shape[0], : view.shape[1]]
        a, b = xx + (left - 2 * x + 0.5), yy + (top - 2 * y + 0.5)
        dx, dy = 2 * (u - x), 2 * (v - y)
        t = np.clip((a * dx + b * dy) / max(1, dx * dx + dy * dy), 0, 1)
        view[(a - t * dx) ** 2 + (b - t * dy) ** 2 <= 4] = rgb
    return pixels


def components(mask):
    return ndimage.label(mask, np.ones((3, 3)))[0]


def dominant(area):
    colors, counts = np.unique(area[area != BARE], return_counts=True)
    assert colors.size, "marked detail has no coverage"
    return colors[counts.argmax()]


def visual(subject, pixels):
    # Each source pixel at 80 mm occupies 10 x 10 preview samples.
    def area(name, field=pixels):
        x, y, u, v = MARKS[subject][name]
        return field[10 * y : 10 * v, 10 * x : 10 * u]

    def labels(name, field):
        return set(np.unique(area(name, field))) - {0}

    if subject != "flower":
        assert dominant(area("highlight")) != dominant(area("surround")), subject
    if subject == "bird":
        intensity = []
        for name in ("shadow", "midtone", "light"):
            rgb = area(name)
            assert np.any(rgb != BARE), name
            # The bare sentinel is all ones, equivalent to white in each channel.
            intensity.append(np.mean([(rgb >> shift) & 255 for shift in (16, 8, 0)]))
        assert intensity[0] < intensity[1] < intensity[2], intensity
        return
    # A stitch centered exactly on a source edge coats two adjacent samples.
    # Check the gap interior and require separate components across the full gap.
    assert np.all(area("gap")[2:-2, 2:-2] == BARE), subject
    occupied = components(pixels != BARE)
    if subject == "character":
        assert np.all(area("center") == BARE)
        lash = labels("lash", occupied)
        loop = labels("outline", occupied)
        assert lash and loop and not lash & loop
        assert any(
            area("center", ndimage.binary_fill_holes(occupied == i)).all() for i in loop
        )
    else:
        petal = dominant(area("petal"))
        dominant(area("neighbor"))
        assert not labels("petal", occupied) & labels("neighbor", occupied)
        vein = dominant(area("veinStart"))
        assert vein != petal and vein == dominant(area("veinEnd"))
        paths = components(pixels == vein)
        assert labels("veinStart", paths) & labels("veinEnd", paths)


def invoke(binary, src, width, path, error=None):
    size = [] if width is None else ["--width", f"{width}mm"]
    cmd = [binary, "digitize", src, *size, "-o", path]
    job = subprocess.run(
        cmd, check=False, capture_output=True, text=True, env={**os.environ, "PATH": ""}
    )
    if error:
        assert job.returncode > 0 and re.search(error, job.stderr, re.IGNORECASE), (
            cmd,
            job.stderr,
        )
    else:
        assert job.returncode == 0 and path.is_file(), (cmd, job.stderr)
    return job.stderr


def export(binary, probe, folder, src, width, repeat=False):
    shape, initial, events = plan(probe, src, width)
    expected = render(shape, (initial, events))
    diagnostics = []
    for fmt in ("pes", "dst"):
        files = []
        for attempt in range(2 if repeat else 1):
            out = folder / f"{src.stem}-{width}-{attempt}.{fmt}"
            diagnostics.append(invoke(binary, src, width, out))
            files.append(
                (out.read_bytes(), sidecar(out).read_bytes() if fmt == "dst" else None)
            )
        assert files[0] == files[-1], (src, fmt, "not reproducible")
        decoded = compare(out, initial, events)
        preview = render(shape, decoded)
        assert np.array_equal(preview, expected), out
    print(f"{src.name} {width}mm: plan, PES, DST and previews agree", flush=True)
    return decoded, preview, diagnostics


def ring_image(hidden=(0, 0, 0, 0)):
    image = Image.new("RGBA", (200, 100), hidden)
    pen = ImageDraw.Draw(image)
    pen.rectangle((10, 20, 69, 79), "black")
    pen.rectangle((20, 30, 59, 69), hidden)
    pen.rectangle((73, 20, 82, 79), "black")
    return image


def crosses(x, y, u, v, rect):
    # Intersect the open rectangle with the parameter interval of the entire stitch.
    left, top, right, bottom = rect
    start, end = 0, 1
    for a, b, lo, hi in ((x, u, left, right), (y, v, top, bottom)):
        if a == b:
            if not lo < a < hi:
                return False
        else:
            first, last = sorted(((lo - a) / (b - a), (hi - a) / (b - a)))
            start, end = max(start, first), min(end, last)
    return start < end


def check_ring(stream, preview, mm):
    scale = mm / 20
    left, inside, far, right, bar, end = [
        int(x * scale + 0.5) for x in (10, 20, 60, 70, 73, 83)
    ]
    for x, y, u, v, _ in segments(*stream):
        assert not crosses(x, y, u, v, (inside, 30 * scale, far, 70 * scale)), (
            x,
            y,
            u,
            v,
        )
        assert max(x, u) <= right or min(x, u) >= bar, (x, y, u, v)
    mask = preview != BARE
    labels = components(mask)
    ring = labels[:, : 2 * right + 2]
    assert len(set(np.unique(ring)) - {0}) == 1, "disconnected ring"
    assert ndimage.binary_fill_holes(ring != 0)[int(100 * scale), int(80 * scale)]
    assert np.any(mask[:, 2 * bar :]) and not np.any(
        mask[:, 2 * right + 2 : 2 * bar - 2]
    )

    # Use the envelope of the sewn paths. A single scan line can pass between
    # rows of the fill or through the middle of a zigzag instead of its tips.
    across, down = [], []
    for x, y, u, v, _ in segments(*stream):
        down.extend((y, v))
        for a, b in ((x, y), (u, v)):
            if 30 * scale < b < 70 * scale:
                across.append(a)
        if min(y, v) < 50 * scale < max(y, v):
            across.append(x + (u - x) * (50 * scale - y) / (v - y))
    measured = (
        min(across),
        max(x for x in across if x <= inside),
        min(x for x in across if x >= far),
        max(x for x in across if x <= right),
        min(x for x in across if x >= bar),
        max(across),
        min(down),
        max(down),
    )
    target = (
        left,
        inside,
        far,
        right,
        bar,
        end,
        20 * scale,
        80 * scale,
    )
    assert all(abs(a - b) <= 1 for a, b in zip(measured, target)), (measured, target)
    assert abs(measured[2] - measured[1] - 40 * scale) <= 1, measured
    assert abs(measured[4] - measured[3] - 3 * scale) <= 1, measured
    return measured


def shaded_ring(run, folder):
    image = Image.new("RGBA", (160, 120))
    for y in range(10, 110):
        for x in range(10, 120):
            if 14**2 <= (x - 65) ** 2 + (y - 60) ** 2 <= 49**2:
                level = 70 + x + (x * 37 + y * 43) % 9
                image.putpixel((x, y), (level, level, level, 255))
    image.paste("#116699", (132, 20, 140, 100))
    path = folder / "shaded-ring.png"
    image.save(path)
    (_, events), preview, _ = run(path, 80)
    mask = np.asarray(image.resize((1600, 1200), Image.Resampling.NEAREST))[:, :, 3] > 0
    assert (preview[mask] != BARE).mean() > 0.5
    assert np.all(preview[520:680, 570:730] == BARE)
    assert np.all(preview[:, 1160:1310] == BARE)
    assert dominant(preview[:, 1320:1400]) == 0x116699
    levels = [dominant(preview[320:430, x : x + 80]) & 255 for x in (350, 610, 870)]
    assert levels[0] < levels[1] < levels[2], levels

    x = y = short = changes = 0
    travel = 0.0
    for i, (kind, *args) in enumerate(events):
        if kind == "C":
            changes += 1
        if kind in ("J", "S"):
            length = math.dist((x, y), args) / 10
            if kind == "J":
                assert not i or events[i - 1] == ("T",), "untrimmed travel"
                travel += length
            else:
                assert length > 0
                short += length < 0.5
            x, y = args
    trims = events.count(("T",))
    print(f"Shaded ring: {trims} trims, {travel:.1f} mm travel, {short} short stitches")
    assert trims < 190 and travel < 1500 and short < 1300 and changes <= 12


def samples(run, folder):
    def image(name, source, mm):
        path = folder / f"{name}.png"
        source.save(path)
        return run(path, mm)

    ring = ring_image()
    original, preview, _ = image("ring", ring, 60)
    sides = check_ring(original, preview, 60)
    small, preview, _ = image("ring", ring, 30)
    check_ring(small, preview, 30)
    doubled, preview, _ = image(
        "double", ring.resize((400, 200), Image.Resampling.NEAREST), 60
    )
    enlarged = check_ring(doubled, preview, 60)
    assert all(abs(a - b) <= 1 for a, b in zip(sides, enlarged)), (sides, enlarged)
    hidden, _, _ = image("hidden", ring_image((91, 17, 221, 0)), 60)
    assert hidden == original, "hidden RGB changed plan"

    disk = Image.new("RGB", (100, 100), "white")
    pen = ImageDraw.Draw(disk)
    pen.ellipse((10, 10, 89, 89), "black")
    pen.ellipse((42, 42, 57, 57), "white")
    _, preview, _ = image("disk", disk, 50)
    assert np.all(preview[:80] == BARE) and np.all(preview[-80:] == BARE)
    assert np.all(preview[:, :80] == BARE) and np.all(preview[:, -80:] == BARE)
    assert dominant(preview[450:550, 450:550]) == 0xFFFFFF
    assert dominant(preview[200:350, 450:550]) == 0

    square = Image.new("RGBA", (100, 100))
    square.paste((0, 0, 0, 128), (29, 29, 71, 71))
    square.paste("black", (30, 30, 70, 70))
    _, preview, _ = image("fringe", square, 50)
    assert dominant(preview[350:650, 350:650]) == 0
    outer = preview.copy()
    outer[298:702, 298:702] = BARE
    assert not np.any(outer == 0), "black fringe contour"

    subtle = Image.new("RGBA", (160, 144))
    for x in range(24, 112):
        gray = 116 + (x - 24) // 4
        subtle.paste((gray, gray, gray, 255), (x, 60, x + 1, 102))
    _, preview, _ = image("subtle", subtle, 80)
    bands = []
    for key in ("shadow", "midtone", "light"):
        x, y, u, v = MARKS["bird"][key]
        area = preview[10 * y : 10 * v, 10 * x : 10 * u]
        assert np.any(area != BARE)
        bands.append((area & 255).mean())
    assert bands[0] < bands[1] < bands[2], bands

    large = Image.new("RGBA", (2304, 2304), (255, 0, 0, 0))
    large.paste("#123456", (576, 576, 1728, 1728))
    _, preview, diagnostics = image("large", large, 40)
    assert all("2304x2304" in msg and "2000x2000" in msg for msg in diagnostics)
    assert dominant(preview[300:500, 300:500]) == 0x123456
    assert np.all(preview[:, :190] == BARE) and np.all(preview[610:] == BARE)

    ambiguous = Image.new("RGB", (30, 20), "#345678")
    _, _, diagnostics = image("solid", ambiguous, 30)
    for warning in diagnostics:
        assert "ambiguous" in warning.lower() and "600" in warning and "#345678" in warning

    spots = Image.new("RGBA", (75, 75))
    for i in range(225):
        x, y = i % 15 * 5, i // 15 * 5
        rgb = (i * 37 % 256, i * 73 % 256, i * 11 % 256, 255)
        spots.paste(rgb, (x, y, x + 4, y + 4))
    stream, preview, diagnostics = image("spots", spots, 75)
    assert sum(e[0] == "C" for e in stream[1]) < 200
    assert all("thread" in msg.lower() for msg in diagnostics)
    assert components(preview != BARE).max() == 225

    slit = Image.new("RGBA", (1000, 500), "black")
    slit.paste((0, 0, 0, 0), (500, 0, 501, 500))
    _, _, diagnostics = image("slit", slit, 10)
    for warning in diagnostics:
        for detail in (r"gap", r"collaps", r"column\s+500\b", r"\b10(?:\.0+)?\s*mm"):
            assert re.search(detail, warning, re.IGNORECASE), warning
    slit.paste((0, 0, 0, 0), (490, 0, 510, 500))
    stream, preview, diagnostics = image("wide", slit, 50)
    for warning in diagnostics:
        assert not re.search("gap|slit", warning, re.IGNORECASE), warning
    assert np.all(preview[:, 492:508] == BARE)
    edges = [p for x, y, u, v, _ in segments(*stream) for p in (x, u)]
    assert (
        max(x for x in edges if x < 250) == 245
        and min(x for x in edges if x >= 250) == 255
    )


def automatic_size(binary, folder):
    source = folder / "portrait.png"
    widths = []
    for thickness in (30, 2):
        image = Image.new("RGBA", (123, 320))
        image.paste("black", (16, 20, 16 + thickness, 300))
        image.save(source)
        sizes = set()
        for fmt in ("pes", "dst"):
            auto = folder / f"auto.{fmt}"
            message = invoke(binary, source, None, auto)
            match = re.search(r"--width (\d+(?:\.\d+)?)mm", message)
            assert match, message
            sizes.add(float(match[1]))
            fixed = folder / f"fixed.{fmt}"
            invoke(binary, source, match[1], fixed)
            assert auto.read_bytes() == fixed.read_bytes()
            if fmt == "dst":
                assert sidecar(auto).read_bytes() == sidecar(fixed).read_bytes()
        assert len(sizes) == 1
        widths.append(sizes.pop())
    assert 0 < widths[0] < widths[1] <= 200 * 123 / 320, widths
    print("Automatic width fits the portrait, increases for fine detail and replays exactly")


def check_example(binary, folder):
    base = ROOT / "examples" / "sunbird"
    for fmt in ("pes", "dst"):
        name = f"sunbird.{fmt}"
        invoke(binary, base / "sunbird.png", 80, folder / name)
        assert (folder / name).read_bytes() == (base / name).read_bytes(), name
        if fmt == "dst":
            assert sidecar(folder / name).read_bytes() == sidecar(base / name).read_bytes()
    stream = decode(base / "sunbird.pes")
    compare(base / "sunbird.dst", *stream)
    preview = render((1200, 1600), stream)
    rgb = np.stack([(preview >> shift) & 255 for shift in (16, 8, 0)], axis=2)
    with Image.open(base / "preview.png") as saved:
        assert np.array_equal(rgb, np.asarray(saved.convert("RGB")))
    print("The example files and decoded stitch preview match this executable")


def invalid(binary, folder):
    good = ART / "flower.png"
    data = good.read_bytes()
    truncated, crc, huge = [
        folder / f"{name}.png" for name in ("truncated", "crc", "huge")
    ]
    truncated.write_bytes(data[:-6])
    crc.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    Image.new("RGBA", (4097, 1)).save(huge)
    oversized = folder / "oversized.png"
    with oversized.open("wb") as file:
        file.truncate(64 * 1024 * 1024 + 1)
    cases = [
        (truncated, 80, "truncat|missing|short"),
        (crc, 80, "checksum|crc"),
        (huge, 80, "limit|dimension|budget"),
        (oversized, 80, "64 MiB"),
    ]
    cases.extend(
        (good, width, "width|finite|positive") for width in (0, -1, "NaN", "inf")
    )
    for ext in ("pes", "dst", "xyz"):
        out = folder / f"invalid.{ext}"
        files = [out, sidecar(out)] if ext == "dst" else [out]
        for existing in (False, True):
            if existing:
                for path in files:
                    path.write_bytes(b"keep")
            jobs = cases if ext != "xyz" else [(good, 80, "extension|unsupported")]
            for src, width, error in jobs:
                invoke(binary, src, width, out, error)
                for path in files:
                    assert (
                        path.read_bytes() == b"keep" if existing else not path.exists()
                    ), path
    blocked = folder / "blocked.pes"
    blocked.mkdir()
    invoke(binary, good, 80, blocked, "write|directory|regular file")
    assert blocked.is_dir()
    dst = folder / "blocked.dst"
    sidecar(dst).mkdir()
    invoke(binary, good, 80, dst, "threads.txt")
    assert not dst.exists()
    dst.write_bytes(b"keep")
    invoke(binary, good, 80, dst, "threads.txt")
    assert dst.read_bytes() == b"keep"
    print("Invalid jobs preserved destinations")


def fixtures():
    for subject in (character, flower, bird):
        with Image.open(ART / f"{subject.__name__}.png") as source:
            assert source.tobytes() == draw(subject).tobytes()
            rgba = np.asarray(
                source.resize((1600, 1440), Image.Resampling.NEAREST), np.int32
            )
        r, g, b, a = rgba.transpose(2, 0, 1)
        visual(subject.__name__, np.where(a, (r << 16) | (g << 8) | b, BARE))
    # One stationary penetration covers 12 pixel centers, with the last thread on top.
    dot = render((10, 10), (0, [("J", 2, 2), ("S", 2, 2), ("C", 7), ("S", 2, 2)]))
    assert (dot == 7).sum() == 12 and not (dot == 0).any()
    print("Illustrations, annotations and stroke sampling passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", nargs="?", type=Path, default=ROOT / "magnolia")
    parser.add_argument("--fixtures", action="store_true")
    args = parser.parse_args()
    fixtures()
    if args.fixtures:
        return
    binary = args.binary.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        probe = build_probe(folder / "driver")

        def run(src, mm, repeat=False):
            return export(binary, probe, folder, src, mm, repeat)

        for name in ("character", "flower", "bird"):
            _, preview, _ = run(ART / f"{name}.png", 80, True)
            visual(name, preview)
        x, y = MARKS["flower"]["selection"]
        subprocess.run([probe, ART / "flower.png", "edit", str(x), str(y)], check=True)
        print("The edited petal has horizontal fill at 40 and 80 mm")
        samples(run, folder)
        shaded_ring(run, folder)
        automatic_size(binary, folder)
        check_example(binary, folder)
        invalid(binary, folder)


if __name__ == "__main__":
    main()
