# Magnolia

Magnolia turns a PNG into a PES or DST embroidery file. It chooses a size, stitches, thread colors, and sewing order. Use `--width` when you know the size you need.

## Convert an image

Build with Blood 0.0.19 and a native linker. From the repository root:

```sh
blood build -o magnolia
./magnolia digitize tests/artwork/flower.png -o flower.pes
./magnolia digitize tests/artwork/flower.png -o flower.dst
```

Without `--width`, Magnolia starts with an 80 mm long side. Thin marks and narrow gaps can raise the suggested size to 140 mm. If enlargement adds too many trims, thread changes, or stitches under 0.5 mm, Magnolia prefers the starting size unless it loses too much stitch coverage. It also retries at that size if the larger plan exceeds the event limit. Very narrow canvases can use up to 200 mm. Check the result against your hoop before sewing.

Magnolia prints the chosen width to stderr, for example `automatic width: --width 85.0mm`. Pass that argument to reproduce the same plan, as in `./magnolia digitize tests/artwork/flower.png --width 85.0mm -o flower.pes`. An explicit width must be positive and end in `mm`. It includes transparent margins. The height follows the canvas aspect ratio.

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

Transparent pixels stay bare. Magnolia also clears near-transparent haze connected to the border when the artwork has stronger marks. It blends other partial coverage over a uniform opaque border color, or white if the border varies.

On opaque artwork, Magnolia looks for a consistent border color, even when the edges contain some noise. It can also clear a repeating two-tone background when it covers most of the canvas and the subject stands out against both shades. Magnolia removes only matching areas connected to the border, so enclosed highlights survive. It keeps ambiguous backgrounds and warns you. For precise control, make the unwanted background transparent before conversion.

Tracing groups neighboring pixels by color. On noisy images, it smooths local variations while keeping sharp edges separate. The planner simplifies stepped outlines and chooses running stitches, satin crossings, fill rows, or up to six tonal bands per region. Wide fills sew alternate rows before returning for the rows between them. This avoids closely spaced needle holes at every turn.

The planner groups work by thread and looks for nearby paths it can enter from either end. It checks connectors against the region and routes around holes. When it cannot find a safe short route, it requests a trim and jumps. Photos and fine textures can still need many stops. Inspect the preview and stitch out a sample on your fabric.

### Limits

- The decoder accepts up to 64 MiB of input, 4,096 pixels per side, and 129 MiB of decompressed scanlines. Tracing resamples canvases over 4 million pixels and reports the new dimensions.
- Tracing allows 65,536 regions and 1 million distinct boundary edges. Highly textured or noisy images can exceed these limits.
- Each canvas axis must round to at least one 0.1 mm step and measure at most 200 mm. Planning allows 64 million grid positions across all band bounding boxes and 200,000 events. Empty artwork or an image with no sewable detail fails.
- Above 24 colors, small accents can share similar threads. The palette holds at most 200 threads, with priority for colors that cover more area. Magnolia reports any consolidation. The writers preserve the planned colors.

## Use the Blood API

The public operations work in memory and fail with `magnolia.Error`. This example edits the broad petal in `tests/artwork/flower.png`. Give it the PNG bytes. Selection uses zero-based pixels from the top left of the traced canvas.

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

Call `magnolia.automatic_width_mm(design)?` for the same width the CLI would choose. Sizing may compare two stitch plans. Replan the same design to keep edits at another size. Read `Plan.warnings` for scale losses. To export identical sewing in both formats, pass the same plan to `magnolia.pes` and `magnolia.dst`. The latter returns `bytes` and `threads`. The [composition guide](docs/stitches.md) shows how to build a plan from underlay, fill, satin, and running stitches without an image.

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

The Python scripts use `uv` and pinned development dependencies only. They check decoded PNG samples, binary I/O, raw format records, and independent reader traces. The acceptance check runs the standalone program with an empty `PATH`. It compares both decoded event streams and rendered previews with the in-memory plan, checks that an automatic width replays exactly, and verifies error handling. A shaded ring test measures short stitches, trims, and jump distance while checking the hole, shading, and separate bar. [The artwork generator](tools/artwork.py) recreates the [original illustrations](tests/artwork). The adjacent `marks.json` records the areas the verifier checks.

The [digitizer specification](docs/digitizer.md) defines the digital checks. They do not predict a physical stitch-out or guarantee compatibility with a particular machine, fabric, or hoop.
