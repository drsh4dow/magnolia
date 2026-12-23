# Magnolia

Magnolia turns a PNG into a PES or DST embroidery file. Give it the width of the whole canvas, including transparent margins. It chooses the stitches, thread colors, sewing order, and travel without prompting for a mode.

## Convert an image

Build with Blood 0.0.19 and a native linker. From the repository root:

```sh
blood build -o magnolia
./magnolia digitize tests/artwork/flower.png --width 80mm -o flower.pes
./magnolia digitize tests/artwork/flower.png --width 80mm -o flower.dst
```

You can also run `blood run -- digitize tests/artwork/bird.png --width 80mm -o bird.pes`. Use a positive width with the `mm` suffix. The height follows the PNG's aspect ratio.

- `.pes` selects [PES 6 stitch-only](docs/pes.md) with a custom RGB thread chart. Readers that use only the embedded PEC palette can display different colors.
- `.dst` selects [Tajima DST](docs/dst.md). Load threads in the order listed in `flower.dst.threads.txt`, including repeats. Three stationary jumps before travel mark a trim. Controllers that infer cuts from any three jumps may cut long travel too.

Warnings on stderr identify details that disappear on the 0.1 mm grid. Magnolia reports up to eight collapsed gap positions on each axis and gives locations for the first eight lost regions. Try a larger width if a gap closes or a region is too small to sew. Invalid jobs exit nonzero. Magnolia encodes the complete result before writing it and writes the DST thread list first. A failed thread-list write leaves the DST untouched. The two files are separate writes, so a later DST write failure can leave a new list beside an older DST.

## Example: Sunbird

| Original PNG | Stitch preview |
| --- | --- |
| <img src="examples/sunbird/sunbird.png" width="320" alt="A blue-green bird facing a red flower"> | <img src="examples/sunbird/preview.png" width="320" alt="Stitch rows and color bands on the bird and flower"> |

Magnolia digitizes the full canvas at 80 mm wide, including the transparent margins. It warns about details too small to sew at this size and omits them. The preview shows stitches decoded from the PES file, not a physical sew-out.

Download the [original PNG](examples/sunbird/sunbird.png), [PES](examples/sunbird/sunbird.pes), [DST](examples/sunbird/sunbird.dst), or [DST thread list](examples/sunbird/sunbird.dst.threads.txt).

To reproduce both embroidery files and the thread list, run these commands from the repository root:

```sh
./magnolia digitize examples/sunbird/sunbird.png --width 80mm -o sunbird.pes
./magnolia digitize examples/sunbird/sunbird.png --width 80mm -o sunbird.dst
```

## How the artwork becomes stitches

[PNG decoding](docs/png.md), tracing, planning, and both writers use Blood and its standard library. The program needs no external converter, foreign binding, network connection, or embroidery machine.

Transparent pixels stay bare. Partial alpha blends over a uniform opaque border color, or white when there is no such border. On a fully opaque image, Magnolia removes a uniform border's connected background but preserves enclosed highlights. If the image is solid or the border varies, it keeps the whole image and reports the choice.

Tracing groups four-connected pixels whose neighboring RGB channels differ by at most 24. Regions share pixel-edge boundaries and keep local color samples. Planning scales both axes by the same ratio, then chooses contours, satin crossings, fill rows, or up to six tonal bands per region. It varies row spacing across shading. Outlines provide a foundation for flat automatic fills. Travel between disconnected paths uses jumps instead of sewing across bare fabric.

### Limits

- The decoder accepts up to 64 MiB of input, 4,096 pixels per side, 4 million pixels total, and 32 MiB of decompressed scanlines.
- Tracing allows 65,536 regions and 1 million distinct boundary edges. Highly textured or noisy images can exceed these limits.
- Each canvas axis must round to at least one 0.1 mm step and measure at most 200 mm. Planning allows 64 million grid positions across all band bounding boxes and 200,000 events. Empty artwork or an image with no sewable detail fails.
- Above 200 layers, planning groups work by thread. If more than 200 distinct colors remain, Magnolia gives larger regions priority when choosing 200 threads. It reports how many colors use the nearest available RGB match. Both writers preserve the resulting plan.

## Use the Blood API

The public operations work in memory and fail with `magnolia.Error`. This example edits the broad petal in `tests/artwork/flower.png`. Give it the PNG bytes. Selection uses zero-based source pixels from the top left.

```blood
fn digitize_pair(data: [u8]) -> (Vec<u8>, magnolia.Dst) fails { magnolia.Error } {
	let raster = magnolia.decode_png(data, magnolia.DecodeLimits {})?
	let design = magnolia.trace(raster)?
	let petal = magnolia.select(design, 40, 63)?
	design.regions[petal].direction = .Horizontal
	let small = magnolia.plan(design, 40.0)?
	let large = magnolia.plan(design, 80.0)?
	(magnolia.pes(small)?, magnolia.dst(large)?)
}
```

Replan the same design to keep edits at another size. Read `Plan.warnings` for scale losses. To export identical sewing in both formats, pass the same plan to `magnolia.pes` and `magnolia.dst`. The latter returns `bytes` and `threads`. The [composition guide](docs/stitches.md) shows how to build a plan from underlay, fill, satin, and running stitches without an image.

## Verify the output

```sh
blood check
blood test
blood build -o magnolia
uv run tools/check_png.py
uv run tools/check_pes.py
uv run tools/check_dst.py
uv run tools/acceptance.py ./magnolia
```

The Python scripts use `uv` and pinned development dependencies only. They check decoded PNG samples, binary I/O, raw format records, and independent reader traces. The acceptance check runs the standalone program with an empty `PATH`. It compares both decoded event streams and rendered previews with the in-memory plan, checks repeated exports, and verifies error handling. [The artwork generator](tools/artwork.py) recreates the [original illustrations](tests/artwork). The adjacent `marks.json` records the areas the verifier checks.

The [digitizer specification](docs/digitizer.md) defines the digital checks. They do not predict a physical stitch-out or guarantee compatibility with a particular machine, fabric, or hoop.
