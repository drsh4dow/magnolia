# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==13.0.0", "pyembroidery==1.5.1", "numpy==2.5.5", "scipy==1.18.1"]
# ///
"""Verify thread budgets from machine files. Use --regenerate to update the example."""

import argparse
import math
import re
import subprocess
import tempfile
from itertools import pairwise
from pathlib import Path

import numpy as np
from acceptance import (
    BARE,
    ROOT,
    compare,
    crosses,
    decode,
    dominant,
    render,
    segments,
    sidecar,
)
from PIL import Image, ImageDraw

EXAMPLE = ROOT / "examples/thread-budget"
PALETTE = "#54869A,#183e54,#Ff522B"


def mug():
    image = Image.new("RGBA", (160, 120))
    pen = ImageDraw.Draw(image)
    dark, light, red = "#193f55", "#54869a", "#ff512a"
    pen.rounded_rectangle((90, 45, 146, 90), 21, dark)
    pen.rounded_rectangle((97, 55, 135, 80), 12, (0, 0, 0, 0))
    pen.rounded_rectangle((16, 39, 108, 109), 24, dark)
    pen.rectangle((16, 39, 108, 72), dark)
    image.paste(light, (16, 39, 57, 110), image.getchannel("A").crop((16, 39, 57, 110)))
    pen.rounded_rectangle((25, 48, 29, 64), 3, "white")
    for x in (72, 86):
        pen.ellipse((x - 8, 60, x + 8, 76), red)
    pen.polygon([(64, 70), (94, 70), (79, 87)], red)
    for x in (44, 62, 80):
        pen.line([(x, 31), (x - 4, 24), (x + 2, 15), (x, 9)], dark, 3)
    return image


def ramp():
    image = Image.new("RGBA", (160, 120))
    for x in range(10, 150):
        level = 20 + 3 * (x - 10) // 2
        image.paste((level, level, level, 255), (x, 30, x + 1, 90))
    return image


def invoke(binary, src, *args, reject=False):
    command = [binary, "digitize", src, *args]
    job = subprocess.run(
        command, check=False, capture_output=True, text=True, env={"PATH": ""}
    )
    if reject:
        assert job.returncode > 0 and job.stderr, (command, job)
    else:
        assert job.returncode == 0, (command, job.stderr)
    return job.stderr


def invalid(binary, src):
    out = src.with_suffix(".dst")
    for path in (out, sidecar(out)):
        path.write_bytes(b"keep")
    cases = [
        ("--colors", s) for s in ("", "0", "-1", "+2", "1.5", "２", "201", "9" * 40)
    ]
    cases += [
        ("--palette", s)
        for s in (
            "",
            "#fff",
            "abcdef",
            "#abcdeg",
            "#00000000",
            "#123456,",
            "#123456, #abcdef",
            ",".join(["#123456"] * 201),
        )
    ]
    cases += [
        ("--colors",),
        ("--colors", "1", "--colors", "2"),
        ("--palette", PALETTE, "--palette", PALETTE),
        ("-o", out),
        ("--width", "80mm", "--width", "80mm"),
    ]
    for args in cases:
        invoke(binary, src, "-o", out, *args, reject=True)
        assert out.read_bytes() == sidecar(out).read_bytes() == b"keep", args


def machine(stream, expected):
    initial, events = stream
    threads = [initial] + [event[1] for event in events if event[0] == "C"]
    assert len(threads) == len(expected) and set(threads) == expected, threads
    assert {rgb for *_, rgb in segments(*stream)} == expected
    x = y = short = stitches = 0
    travel = 0.0
    for i, (kind, *args) in enumerate(events):
        if kind in ("S", "J"):
            length = math.dist((x, y), args) / 10
            if kind == "J":
                assert not i or events[i - 1] == ("T",), "untrimmed travel"
                travel += length
            else:
                assert length > 0
                short += length < 0.5
                stitches += 1
            x, y = args
    trims = events.count(("T",))
    print(
        f"{len(threads) - 1} changes, {trims} trims, {travel:.1f} mm travel, "
        f"{short}/{stitches} stitches under 0.5 mm"
    )
    assert trims < 30 and travel < 500 and short < stitches / 10
    assert stitches < 4500, "excessive sewing on the sample"


def export(binary, src, name, expected, *options, auto=False):
    print(f"{src.stem} {name}:", end=" ")
    widths = set()
    for fmt in ("pes", "dst"):
        out = src.with_name(f"{name}.{fmt}")
        width = "80mm"
        if auto:
            original = src.with_name(f"auto-{name}.{fmt}")
            msg = invoke(binary, src, *options, "-o", original)
            match = re.search(r"--width (\d+(?:\.\d+)?mm)", msg)
            assert match, msg
            width = match[1]
            widths.add(width)
        invoke(binary, src, "-o", out, "--width", width, *options)
        if auto:
            assert original.read_bytes() == out.read_bytes(), out
            if fmt == "dst":
                assert sidecar(original).read_bytes() == sidecar(out).read_bytes()
    assert len(widths) <= 1, widths
    stream = decode(src.with_name(f"{name}.pes"))
    compare(src.with_name(f"{name}.dst"), *stream)
    machine(stream, expected)
    if not auto:
        return stream, render((1200, 1600), stream)


def check_mug(stream, pixels):
    # At 80 mm each source pixel spans 5 machine units or 10 rendered pixels.
    for x, y, u, v, _ in segments(*stream):
        assert not crosses(x, y, u, v, (545, 310, 670, 370)), "sewn through handle"
    mask = pixels != BARE
    assert not mask[610:750, 1110:1330].any()
    assert not mask[335:375].any(), "steam joined to cup"
    for x in (440, 620, 800):
        assert mask[110:300, x - 65 : x + 55].any(axis=1).mean() > 0.9, (
            "lost thin steam"
        )


def accent_control(image, pixels):
    # A largest-area chooser spends both slots on blues. Map those to the
    # available spools, then recolor the heart with the nearest selected spool.
    colors = sorted(image.getcolors(), reverse=True)
    ground, shade, heart = [rgb[:3] for _, rgb in colors if rgb[3]][:3]
    palette = [bytes.fromhex(s[1:]) for s in PALETTE.split(",")]
    chosen = [min(palette, key=lambda p: math.dist(rgb, p)) for rgb in (ground, shade)]
    naive = min(chosen, key=lambda p: math.dist(heart, p))
    sewn = int(dominant(pixels[650:770, 730:860])).to_bytes(3)
    body = int(dominant(pixels[460:550, 620:1010])).to_bytes(3)
    assert math.dist(heart, sewn) < math.dist(heart, naive)
    assert math.dist(body, sewn) > math.dist(chosen[0], naive)


def preview(image, mono, limited):
    sheet = Image.new("RGB", (1440, 360), "white")
    source = image.resize((480, 360), Image.Resampling.NEAREST)
    sheet.paste(source, mask=source.getchannel("A"))
    for i, pixels in enumerate((mono, limited), 1):
        rgb = np.stack([pixels >> shift for shift in (16, 8, 0)], axis=-1).astype(
            "uint8"
        )
        sheet.paste(
            Image.fromarray(rgb).resize((480, 360), Image.Resampling.LANCZOS),
            (480 * i, 0),
        )
    return sheet


def check(binary, folder, regenerate):
    src = folder / "mug.png"
    image = mug()
    image.save(src)
    invalid(binary, src)
    # Flattening the default threads to black would leave its stitch mask intact.
    _, control = export(
        binary, src, "control", {0x193F55, 0x54869A, 0xFF512A, 0xFFFFFF}
    )
    flat = control != BARE
    stream, mono = export(binary, src, "mono", {0}, "--colors", "1")
    check_mug(stream, mono)
    mask = mono != BARE
    dark = mask[460:550, 620:1010].mean()
    light = mask[480:850, 350:520].mean()
    heart = mask[650:770, 730:860].mean()
    naive_gap = abs(flat[460:550, 620:1010].mean() - flat[480:850, 350:520].mean())
    print(f"Mono coverage: body {dark:.2f}, shade {light:.2f}, heart {heart:.2f}")
    assert dark - light > naive_gap + 0.1 and light > 0.1, (dark, light)
    assert dark > heart + 0.1 and heart > 0.1, (dark, heart)
    assert flat[510:620, 260:290].any()
    assert not mask[510:620, 260:290].any(), "filled highlight"

    options = ("--palette", PALETTE, "--colors", "2")
    pair = {0x183E54, 0xFF522B}
    stream, limited = export(binary, src, "limited", pair, *options)
    check_mug(stream, limited)
    accent_control(image, limited)
    export(binary, src, "replay", pair, *options, auto=True)
    export(
        binary,
        src,
        "available",
        {0x183E54, 0x54869A, 0xFF522B},
        "--palette",
        PALETTE,
    )
    # The paler blue is a worse fit than wider rows of the dark thread.
    export(binary, src, "unused", pair, "--palette", "#75A6AD,#183e54,#Ff522B")
    export(
        binary,
        src,
        "darkest",
        {0x183E54},
        "--colors",
        "1",
        "--palette",
        PALETTE,
        auto=True,
    )
    export(binary, src, "limit", {0x193F55, 0xFF512A}, "--colors", "2")

    src = folder / "ramp.png"
    ramp().save(src)
    _, pixels = export(binary, src, "single", {0x123456}, "--palette", "#123456")
    levels = [
        (pixels[350:850, x : x + 180] != BARE).mean() for x in (140, 510, 880, 1250)
    ]
    assert all(a > b + 0.03 for a, b in pairwise(levels)), levels

    src = folder / "solid.png"
    solid = Image.new("RGBA", (160, 120))
    ImageDraw.Draw(solid).ellipse((30, 10, 129, 109), "white")
    solid.save(src)
    _, pixels = export(
        binary,
        src,
        "solid",
        {0x123456},
        "--colors",
        "200",
        "--palette",
        ",".join(["#123456"] * 200),
    )
    assert (pixels[400:800, 600:1000] != BARE).mean() > 0.1
    assert np.all(pixels[:, :280] == BARE)
    export(binary, src, "ceiling", {0xFFFFFF}, "--colors", "200")

    preview(image, mono, limited).save(folder / "preview.png")
    if regenerate:
        EXAMPLE.mkdir(parents=True, exist_ok=True)
    names = ["mug.png", "preview.png"]
    for name in ("mono", "limited"):
        names.extend([f"{name}.pes", f"{name}.dst", f"{name}.dst.threads.txt"])
    for name in names:
        actual, example = folder / name, EXAMPLE / name
        if regenerate:
            example.write_bytes(actual.read_bytes())
        elif name.endswith(".png"):
            with Image.open(actual) as got, Image.open(example) as saved:
                assert np.array_equal(got, saved), name
        else:
            assert actual.read_bytes() == example.read_bytes(), name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", nargs="?", type=Path, default=ROOT / "magnolia")
    parser.add_argument("--regenerate", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check(args.binary.resolve(strict=True), Path(tmp), args.regenerate)
