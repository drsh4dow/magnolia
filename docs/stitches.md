# Compose stitches in Blood

`magnolia.compose(size: Mm, initial: u32, operations: [Stitch], max_sew_mm: f64) -> Plan fails { Error }` borrows the operations and returns the same `Plan` used by the file writers. It needs no filesystem or host capabilities.

```blood
let origin = Mm { x: 0.0, y: 0.0 }
let corner = Mm { x: 10.0, y: 10.0 }
let size = Mm { x: 13.0, y: 10.0 }
let ops: Vec<Stitch> = [
	.Underlay(StitchBand { min: origin, max: corner, spacing: 2.0 }),
	.Fill(StitchBand { min: origin, max: corner, spacing: 0.5 }),
	.Trim,
	.Satin(StitchBand { min: Mm { x: 11.0, y: 0.0 }, max: size, spacing: 0.5 }),
	.Trim,
	.Run([origin, Mm { x: 10.0, y: 0.0 }, corner, Mm { x: 0.0, y: 10.0 }, origin]),
]
let work = compose(size, 0, ops, 3.0)?
```

## Coordinates and order

`Mm` measures millimeters right and down from the top left. `size` gives the canvas width and height. `initial` and `.Change` take packed `0xRRGGBB` colors. Operations run in list order. `compose` appends one `.End` and limits the result to 200,000 events, including `.End`.

`.Sew(Mm)` and `.Jump(Mm)` each request one absolute endpoint. `.Trim` and `.Change(u32)` retain their positions in the sequence. Use `.Trim` immediately before travel when you need a cut. No operation infers a cut from travel distance.

## Generated paths

Each generated path begins with a jump. Run vertices and band corners must lie between 0 and 200 mm on each axis. A `StitchBand` spans the rectangle between `min` and `max`. Both dimensions must remain positive on the grid.

| Operation | Path |
| --- | --- |
| `.Underlay(band)` | Vertical foundation rows, left to right, alternating down and up. |
| `.Fill(band)` | Horizontal rows, top to bottom, alternating right and left. |
| `.Satin(band)` | A first stitch on each edge, then one per row on alternating edges. Each crossing stays intact. |
| `.Run(vertices)` | A running stitch along at least two vertices. Repeat the first vertex to close an outline. |

Rows start half a spacing inside the rectangle and stop before the opposite edge. `spacing` must be at least 0.1 mm and fit across the row progression. Run, underlay and fill divide lines into equal lengths of at most 2.5 mm before rounding. The limit `max_sew_mm` checks the final movements. It does not set the spacing or subdivide a fixed sew.

## Grid checks

`grid(mm: f64) -> i64 fails { Error }` rounds to the nearest tenth of a millimeter, with ties away from zero. It rejects nonfinite values and grid magnitudes of 2<sup>63</sup> or greater. Each endpoint rounds independently. Absolute positions 0.06, 0.12 and 0.18 mm produce steps 1, 1 and 2. Both sews at step 1 remain in the plan.

`validate_movements(work: Plan, max_sew_mm: f64) fails { Error }` checks a fixed plan without changing it. `compose` calls it before returning. Each canvas axis must span 1 through 2,000 steps. Jumps and sews must land within the canvas, including its edges. Starting at the origin, each sew must fit the positive, finite Euclidean length limit. Writers check their own format restrictions separately.
