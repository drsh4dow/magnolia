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

## Limit thread changes

Use `--colors` to cap the number of spools. Use `--palette` to list the threads you have. You can give either option alone or combine them. Quote the list so your shell passes the `#` characters through.

```sh
./magnolia digitize examples/thread-budget/mug.png --width 80mm --colors 1 -o mono.pes
./magnolia digitize examples/thread-budget/mug.png --palette "#54869A,#183E54,#FF522B" --colors 2 --width 80mm -o limited.dst
```

![Original mug, decoded black-thread plan, and decoded two-thread plan with a red heart](examples/thread-budget/preview.png)

Left to right: [original PNG](examples/thread-budget/mug.png), [one thread](examples/thread-budget/mono.pes), and [two threads](examples/thread-budget/limited.pes). Both previews show stitches decoded from PES on white. Download the [DST files and thread lists](examples/thread-budget).

The mug uses all three palette entries without a cap. Choosing the two largest colors would lose the red heart. Magnolia uses one blue at different densities and keeps the red. With one thread, it leaves the highlight bare and opens the rows across the heart. The monochrome mug needs seven trims to reach separate paths, but no thread changes.

- `--colors` accepts a whole number from 1 to 200. It sets a ceiling. Magnolia can use fewer threads.
- `--palette` accepts 1 to 200 comma-separated `#RRGGBB` values without spaces. Hex digits can use either case. Repeats count toward the input limit but identify one spool. The planner keeps the first occurrence of each color. A cap above the number of distinct entries permits every entry.
- After the input path, give each option at most once, in any order. Invalid options leave the output files untouched.
- Each used thread sews in one block. The palette does not prescribe the sewing order. PES 6 and the DST thread list contain the exact selected RGB values.
- A one-thread budget uses black, or the darkest permitted thread. A palette containing only one distinct RGB value also gives a monochrome plan. The planner assumes light fabric. Pale thread can disappear against it. Test on your fabric before sewing the whole design.

Automatic sizing uses the same thread budget. Keep your thread options unchanged when you replay the printed width.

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

Magnolia automatically traces just the ink when it detects sparse, thin black or dark gray strokes on uniform light paper. It leaves the paper bare even inside closed outlines and reduces antialiased edges to the same ink color as the strokes. `--colors 1` limits the design to one thread. It does not turn filled artwork into outlines.

For other opaque artwork, including filled, shaded, or colored designs, Magnolia looks for a consistent border color, even when the edges contain some noise. It can also clear a repeating two-tone background when it covers most of the canvas and the subject stands out against both shades. Magnolia removes only matching areas connected to the border, so enclosed highlights survive. It keeps ambiguous backgrounds and warns you. For precise control, make the unwanted background transparent before conversion.

Tracing groups neighboring pixels by color. On noisy images, it smooths local variations while keeping sharp edges separate. The planner simplifies stepped outlines and chooses running stitches, satin crossings, fill rows, or up to six tonal bands per region. Wide fills sew alternate rows before returning for the rows between them. This avoids closely spaced needle holes at every turn.

The planner groups work by thread and looks for nearby paths it can enter from either end. It checks connectors against the region and routes around holes. When it cannot find a safe short route, it requests a trim and jumps. Photos and fine textures can still need many stops. Inspect the preview and stitch out a sample on your fabric.

### Limits

- The decoder accepts up to 64 MiB of input, 4,096 pixels per side, and 129 MiB of decompressed scanlines. Tracing resamples canvases over 4 million pixels and reports the new dimensions.
- Tracing allows 65,536 regions and 1 million distinct boundary edges. Highly textured or noisy images can exceed these limits.
- Each canvas axis must round to at least one 0.1 mm step and measure at most 200 mm. Planning allows 64 million grid positions across all band bounding boxes and 200,000 events. Empty artwork or an image with no sewable detail fails.
- The default palette holds at most 200 threads. Above 24 colors, small accents can share similar threads. Magnolia reports when it combines default colors. The writers preserve the planned colors.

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

For a thread budget, pass the same `ThreadBudget` to both sizing and planning:

```blood
fn limited(design: magnolia.Design) -> magnolia.Plan fails { magnolia.Error } {
	let budget = magnolia.ThreadBudget.Palette {
		colors: [0x54869A, 0x183E54, 0xFF522B], limit: .Some(2),
	}
	let width = magnolia.automatic_width_mm_with_budget(design, budget)?
	magnolia.plan_with_budget(design, width, budget)?
}
```

Use `.Limit(1)` for black, `.Palette { colors: [0x14213D], limit: .None }` for a specific thread, or `.Automatic` for the original behavior. The planner works on a new stitch grid. It does not change your design, direction edits, or a plan you already composed.

## Verify the output

```sh
blood check
blood test
blood build -o magnolia
uv run tools/check_png.py
uv run tools/check_pes.py
uv run tools/check_dst.py
uv run tools/acceptance.py ./magnolia
uv run tools/check_budget.py ./magnolia
```

The Python scripts use `uv` and pinned development dependencies only. They check decoded PNG samples, binary I/O, raw format records, and independent reader traces. The acceptance check runs the standalone program with an empty `PATH`. It compares both decoded event streams and rendered previews with the in-memory plan, checks that an automatic width replays exactly, and verifies error handling. A shaded ring test measures short stitches, trims, and jump distance while checking the hole, shading, and separate bar. [The artwork generator](tools/artwork.py) recreates the [original illustrations](tests/artwork). The adjacent `marks.json` records the areas the verifier checks.

The thread-budget check compares the mug with an area-based color choice and a single-color rendering of the original stitch paths. It checks both machine files, including travel, short stitches, holes, and thread changes. Add `--regenerate` to rebuild the mug examples and preview.

The [digitizer specification](docs/digitizer.md) defines the digital checks. They do not predict a physical stitch-out or guarantee compatibility with a particular machine, fabric, or hoop.
