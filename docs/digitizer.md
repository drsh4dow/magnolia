# Automatic embroidery digitizing

Magnolia converts a PNG into a stitch file without manual tracing or a mode flag. The output extension selects PES or DST. DST also gets a list of threads in sewing order.

```sh
magnolia digitize flower.png -o flower.pes
magnolia digitize flower.png --width 80mm -o flower.dst
```

Width includes the entire canvas. An explicit width bypasses automatic sizing. Otherwise, start with an 80 mm long side. Count horizontal and vertical runs of a single region or enclosed gap that would be at most 1 mm thick at that size. Each canvas length of these runs adds 40 mm to the proposed long side, up to 140 mm. For both sizes, aim for at least 0.3 mm on the short side without exceeding 200 mm.

Plan the proposed size first. If it fails, try the starting size. For a successful enlargement, compare against the starting plan only if the larger plan exceeds one of these counts:

- 200 trims
- 24 thread changes
- 2,000 stitches shorter than 0.5 mm

If any count increases by more than both the listed amount and half its starting value, check how much of the artwork the smaller plan still sews. Map each stitch's endpoints and midpoint onto an 80 by 80 grid over the canvas. Ignore jump paths. Use the smaller plan only if it reaches at least seven eighths of the cells marked by the larger plan. Otherwise keep the enlargement, including when only the larger plan succeeds.

These are sizing heuristics, not machine limits. The CLI reads and traces the image once, makes at most two plans, and prints the selected width. Repeating it explicitly must reproduce the same files.

To check the command with a transparent ring and bar:

```sh
magick -size 200x100 xc:none -fill black -draw 'rectangle 10,20 69,29 rectangle 10,70 69,79 rectangle 10,30 19,69 rectangle 60,30 69,69 rectangle 73,20 82,79' ring.png
blood run -- digitize ring.png --width 60mm -o ring.pes
```

## User Stories

1. As an embroiderer, I want to convert a PNG without choosing a size or tracing it by hand.
2. As an illustrator, I want outlines and shading in the same design, so that I need no image-wide mode.
3. As an embroiderer, I want the canvas width to include margins, so that I can place related designs consistently.
4. As an illustrator, I want transparent space left bare, so that the fabric shows through holes and gaps.
5. As an illustrator, I want enclosed highlights preserved, so that eyes remain legible against a matching background.
6. As an embroiderer, I want petal fills to respect their outlines, so that neighboring details stay separate.
7. As an illustrator, I want subtle feather tones to survive, so that shading does not become one flat patch.
8. As an embroiderer, I want to know which details are too small, so that I can retry at a larger width.
9. As a Blood caller, I want to edit a shape and replan it, so that I can keep the edit at another size.
10. As a Blood caller, I want to compose stitch operations, so that I can reuse them without running a command.
11. As an embroiderer, I want PES output with documented version support, so that I can check my reader.
12. As an embroiderer, I want a DST thread list that includes repeats, so that I know what to load at each stop.
13. As an embroiderer, I want an error when a required movement cannot be encoded, so that I do not trust an incomplete file.
14. As a developer, I want to check the actual files without hardware, so that I can detect changed stitches and lost stops.

## Acceptance criteria

- [ ] **The original command produces a PES file.** Check: repeat the recipe above. Expect exit zero and an independently readable, nonempty PES at the requested path. Its sewn paths form a continuous ring and a separate bar. No sewn segment, including underlay, crosses the hole or joins the bar to the ring.
- [ ] **Size can be automatic.** Check both formats on a portrait canvas. Thinner marks at the same aspect ratio should increase the suggested width. Replaying the printed argument must yield identical files, including the thread list. On grids of separate dots, keep useful enlargement but avoid sharp increases in trims, short stitches, or changes. If the larger plan exceeds the event limit, use the starting size when it fits.
- [ ] **Machine travel stays bounded on a noisy gradient.** Check the synthetic shaded ring in `tools/acceptance.py` at 80 mm. Keep its hole, separate bar and ordered shading. Require fewer than 190 trims, less than 1,500 mm of jump travel and fewer than 1,300 stitches under 0.5 mm. Every jump after the first must follow a trim.
- [ ] **Width includes transparent margins.** Check: plan the same PNG at 60 and 30 mm. The canvases measure 60 by 30 and 30 by 15 mm. The design's left margin measures 3 and 1.5 mm. The hole measures 12 and 6 mm across. The gap measures 0.9 and 0.45 mm. Both decoded results keep the hole and gap open. Double every pixel in each dimension and repeat at 60 mm. The physical outlines stay in place within one 0.1 mm grid step.
- [ ] **PNG variants retain their pixels.** Check: decode reference indexed, grayscale, grayscale with alpha, RGB, and RGBA images. Include transparency tables, partial alpha, interlacing, and 16-bit samples. Match dimensions and every straight-alpha RGBA8 sample from an independent decoder. Expand palettes and transparency first. Scale each sample to 0 through 255 by its source maximum, rounding to nearest. Compare stored colors without gamma or profile transforms. Write and reread a binary fixture containing every byte value in order. Expect exact equality.
- [ ] **Background removal preserves the foreground.** Check: compare two transparent rings that differ only in hidden RGB. Expect identical plans. On an opaque white canvas with a black disk and an enclosed white dot, the border stays bare and the dot gets stitches. On a transparent 100 by 100 canvas, center a 40 by 40 black square with a one-pixel black fringe at alpha 128. At 50 mm, expect the design's fringe sample over white to be RGB 127, 127, 127, with no extra black contour around the square.
- [ ] **One command handles mixed artwork.** Check: run the original command with each development illustration below at 80 mm. Decode and render each PES. Require all marked features below, with no mode flag, supplied masks, prompts, or manual corrections.
- [ ] **Lost details are visible to the caller.** Check: use a 1,000 by 500 black rectangle with transparent column 500. At 10 mm width both slit edges round to the same grid point. Expect a warning on stderr naming the collapsed gap, source column 500, and width 10 mm. Repeat at 50 mm with transparent columns 490 through 509. Expect an open 1 mm gap and no loss report for it. Pixel indices start at zero.
- [ ] **Edits survive replanning.** Check: select the flower petal by a marked interior point and set horizontal fill through the Blood interface. Plan at 40 and 80 mm. Its interior fill rows have constant y at both sizes. On 10 and 20 mm squares with fixed 0.5 mm spacing, the larger square has more rows with the same five-step separation. Run the composition check below without file access.
- [ ] **Rounding cannot change the sewing sequence.** Check: use the movement witnesses below. Expect the specified grid endpoints. For a fixed two-point plan starting at x = 0, request one sew to x = 1.06 mm. With either a 1 mm maximum step or an upper x bound of 1 mm, expect rejection after rounding to 1.1 mm. A target of 1.04 mm passes both. Automatic planning may choose shorter stitches before fixing the plan. Writers may never add needle penetrations.
- [ ] **PES preserves the plan.** Check: compare the independently decoded file against the full ordered event and thread witness below. Require the header and thread identities to match the chosen reference profile. Test two distinct planned colors that would collide under a restricted palette. If that profile cannot preserve the distinction, expect a format error. Apply the same rule to an unsupported required trim.
- [ ] **DST preserves the same work.** Check: repeat with `ring.dst` and with the multicolor witness. For `sample.dst`, expect `sample.dst.threads.txt` with one uppercase RGB hex value per line, including repeats. The witness has two color stops and exactly three lines: `#000000`, `#0000FF`, `#000000`. End each line with LF. The normalized DST movements and stops match the same plan as PES.
- [ ] **Both exports are reproducible.** Check: run each development illustration twice per format at the same width. Require identical plans across formats and identical bytes on repeat per output, including the thread list. Independently decode both files. Compare the event streams, colors, and previews as specified below.
- [ ] **Invalid jobs fail visibly.** Check: try a truncated PNG, a bad checksum, dimensions above the documented decode budget, a nonpositive or nonfinite width, an unsupported extension, and an unwritable output. Each exits nonzero with a diagnostic on stderr identifying the cause. No validation or encoding failure creates or replaces a destination. Make the thread-list path unwritable and retry. Expect failure and no new or replaced DST file.
- [ ] **The shipped program uses only Blood.** Check: audit the complete dependency tree and run the conversion with no external converters installed. The PNG decoder, decompression, planning, and writers use Blood throughout. No foreign binding, external process, network service, or hardware is required.

## Constraints

Support arbitrary PNG artwork within documented resource and format limits. Reject unsafe dimensions and excessive expansion before allocating unbounded storage. Test with decoder limits of 100 pixels per axis, 8,000 pixels total, and 32,100 decompressed scanline bytes. For noninterlaced RGBA8, 80 by 100 fits exactly. Reject 101 by 1, 81 by 100, and an extra inflated byte. These are test settings. The builder chooses and documents production budgets. Keep the CLI automatic. The public Blood operations must also work without a filesystem. Deliver PES first, then DST with its companion thread list. Use independent tools only for development and verification.

## Implementation Decisions

- **Ownership.** The shell validates arguments, reads bytes, selects the extension, and writes results. The builder owns public Blood names, types, and signatures. Expose selection by interior point or an equivalent way to identify and edit the selected region. Pure Blood operations decode bytes to a raster, trace a raster to an editable design, plan a design at a width, and encode that same plan as PES bytes or a DST pair. A direct raster-to-stitches pass could rerun at a new width but would lose an edited boundary or direction.
- **Geometry.** Keep the traced canvas dimensions, shared pixel-edge boundaries, outer loops, holes, local color samples, and edits in the design. The [PNG limits](png.md) define when resampling precedes tracing. Measure right and down from the top left. Convert both axes with the same ratio of requested width to canvas pixels. Derive paths, satin columns, fill regions, and tonal layers in millimeters at each size. Never resize finished stitches.
- **Background and shading.** Zero alpha means bare space. Blend partial coverage over the inferred background in stored RGB values, with white as the fallback. On opaque artwork remove only border-connected pixels close to a consistent matte. Use a fixed reference color to avoid following a gradual change across the subject. On artwork with alpha of at least 128 somewhere, remove exterior haze at alpha 12 or less. Report an ambiguous background choice on stderr with the affected area and chosen color. Select run, satin, fill, and tonal treatment locally. Vary thread coverage across gradients while keeping sharp details separate. Choose direction, spacing, underlay, compensation, overlap, order, and travel automatically. Limit compensation at gaps and check entire sewn segments after rounding.
- **Events.** The plan names the initial thread separately. It orders sew and jump endpoints, trims, thread changes, and a final end. Preserve repeated threads, coincident needle penetrations, and the position of every stop. The planner rounds absolute endpoints once to integer tenths of a millimeter, nearest with ties away from zero. Compute deltas afterward. A writer may split a jump only if the records preserve the travel path and cannot create or conceal a trim. Otherwise reject that encoding.
- **Format evidence.** Document candidate PES versions and mappings. Select a default only after independent versioned fixtures establish the layout, palette, units, axes, origin, limits, and command semantics. Establish the same evidence for the supported DST conventions, including how to distinguish long travel from a trim. Keep thread choices in the plan. Writers must not merge blocks or silently substitute colors.

## Testing Decisions

Run real CLI conversions followed by independent file decoding. Use the public Blood interface for pixel checks, edits, constraints, and exact plans that an image cannot reliably induce.

The builder supplies the missing fixtures as part of each outcome. Start with the package entry and greeting test. Probe Blood's binary I/O and audit any decoder dependency before relying on it. Choose independent readers that share no writer logic. Check their results against hand-traced files before selecting the default PES version or DST convention. Record the reader versions, reference files, expected thread values, and command traces with those tests. A profile must pass the positive multicolor witness. Rejection alone cannot qualify a writer.

Prepare original or licensed development PNGs and mark interior, background, and detail areas before tuning. Keep annotations out of conversion. For a repeatable digital comparison, render sewn segments only, in order, as 0.2 mm wide round-ended strokes at 20 pixels per millimeter. Sample pixel centers without antialiasing on a transparent canvas. Use the last thread covering each sample. Compare occupied pixels with eight-neighbor connectivity. A contrasting detail must have covered pixels in its marked area and a different most frequent thread from the adjacent marked fill. Require these results:

- **Illustrated character.** The outline forms a closed connected loop around a bare center. The detached lash stays separate across a bare gap. The enclosed highlight contrasts with its surround.
- **Flower.** A broad petal has sewn interior pixels, a contrasting vein connecting both marked ends, and a bare gap to the adjacent petal.
- **Shaded bird.** A smooth feather ramp has three marked bands. Across the three bands, mean rendered RGB intensity over white increases strictly from shadow through midtone to light. The eye highlight contrasts with the neighboring fill.

For composition, combine underlay and fill on a 10 mm square, a 2 mm wide satin column beside it, and a running outline. Expect foundation stitches before the fill, satin stitches alternating between the two edges, then the closed outline. Plan twice and compare all events.

For a rounding witness, absolute x positions of 0.06, 0.12, and 0.18 mm become 1, 1, and 2 grid steps. Rounding each delta would end at 3. Keep both intentional sew events at step 1.

For the event witness, begin the excerpt in black at x = 9 mm. Sew to x = 10.04 mm, trim, jump to 35.06 mm, change to blue, sew to 36 mm, change back to black, sew to 37 mm, then end. Hold y at 5 mm. With a test jump limit of 12 mm, the 251-step jump can split into 84, 83, and 84 steps. Test the same travel without a trim. Distinguish both traces or explicitly reject the unsupported untrimmed case. The test limit is illustrative, not a claim about either format.

Inspect raw records for movement limits and trim markers before normalizing axes, origin, units, and documented subdivisions of a single jump. Compare events exactly on the plan grid. Deleting a trim, moving a stop across travel, or adding a needle penetration must fail even when endpoints match. Require identical coverage and colors in the plan and both decoded previews after documented thread mapping. Use decoded PES colors and the DST list.

## Out of Scope

- Manual tracing, an editor UI, and a saved project format.
- Machine profiles, hoop or fabric selection, mandatory sew-outs, and claims of universal machine compatibility.
- Hatch access, captures, competitive scoring, and any dependency on a trial.

The [PES](pes.md) and [DST](dst.md) guides document the selected profiles and trim conventions.

## Further Notes

File checks establish what the files contain. They cannot predict a physical stitch-out. A separate comparison with Hatch can use the same public behavior without blocking this work.
