# /// script
# dependencies = ["pillow==13.0.0"]
# ///
"""Regenerate the original development illustrations with uv run tools/artwork.py."""

from pathlib import Path

from PIL import Image, ImageDraw

ART = Path(__file__).resolve().parents[1] / "tests" / "artwork"
INK = "#242043"


def character(d):
    # A startled little air spirit with a window through its belly.
    d.polygon([(21, 53), (24, 12), (58, 35), (92, 35), (121, 13), (119, 60)], INK)
    d.ellipse((18, 23, 124, 132), INK)
    d.ellipse((25, 30, 117, 125), "#66d3c5")
    d.ellipse((39, 69, 104, 118), INK)
    d.ellipse((46, 76, 97, 111), (0, 0, 0, 0))
    for x in (50, 91):
        d.ellipse((x - 11, 37, x + 11, 62), INK)
        d.ellipse((x - 7, 41, x + 1, 49), "white")
    d.polygon([(65, 55), (76, 55), (71, 62)], "#e84f70")
    d.polygon([(127, 46), (143, 33), (148, 39), (131, 52)], INK)


def flower(d):
    # The broad left petal has an uninterrupted red vein. Edit at (40, 63).
    d.line([(93, 70), (102, 135)], "#165852", 6)
    d.polygon([(100, 125), (111, 105), (140, 100), (125, 120)], "#429e78")
    for box in [
        (48, 9, 89, 45),
        (96, 12, 132, 52),
        (113, 57, 153, 92),
        (50, 98, 87, 128),
    ]:
        d.ellipse(box, "#e75066")
    d.ellipse((6, 51, 79, 92), "#ff8580")
    d.rounded_rectangle((17, 69, 71, 74), 2, "#922447")
    d.ellipse((81, 55, 108, 83), "#ffc349")


def bird(d):
    d.polygon([(66, 81), (6, 70), (21, 86), (8, 96), (57, 105)], INK)
    d.polygon([(132, 38), (155, 48), (130, 55)], "#f49b34")
    for x in (86, 105):
        d.line([(x, 105), (x, 129), (x + 10, 129)], "#cc6921", 4)
    d.ellipse((41, 42, 136, 117), "#2e9092")
    d.ellipse((81, 15, 138, 78), "#2e9092")
    d.ellipse((100, 30, 126, 56), INK)
    d.ellipse((110, 34, 120, 44), "white")
    wing = Image.new("1", (160, 144))
    ImageDraw.Draw(wing).ellipse((26, 61, 111, 102), 1)
    ramp = Image.new("RGB", wing.size)
    for x in range(26, 112):
        t = (x - 26) / 85
        rgb = tuple(
            round(a + (b - a) * t) for a, b in zip((20, 28, 91), (207, 246, 239))
        )
        ImageDraw.Draw(ramp).line((x, 61, x, 102), rgb)
    return ramp, wing


def draw(subject):
    image = Image.new("RGBA", (160, 144))
    layer = subject(ImageDraw.Draw(image))
    if layer:
        image.paste(layer[0], mask=layer[1])
    return image


if __name__ == "__main__":
    ART.mkdir(parents=True, exist_ok=True)
    for subject in (character, flower, bird):
        draw(subject).save(ART / f"{subject.__name__}.png")
