# Magnolia DST profile

`dst(plan: Plan) -> Dst` returns `bytes` and `threads` without file access. The CLI writes `sample.dst` and `sample.dst.threads.txt`. Use the first thread at the start and advance one line at each color stop. Each line contains `#RRGGBB` in uppercase followed by LF. Repeats matter. The DST file alone has no RGB information.

## Coordinates and records

The needle starts at the top left of the canvas. A step is 0.1 mm. Positive plan X points right and positive plan Y points down. DST positive Y points up. Each three-byte movement encodes a signed delta per axis with balanced ternary weights 1, 3, 9, 27, and 81. The maximum magnitude is 121 steps per axis.

| Event | Record in hexadecimal |
| --- | --- |
| Sew | `00 00 03` plus movement bits, even for a stationary penetration |
| Jump | `00 00 83` plus movement bits |
| Trim | Exactly three consecutive `00 00 83` records before nonzero travel |
| Change | `00 00 C3` at the current position |
| End | `00 00 F3` once, last |

After removing the explicit trim marker, read each run of jumps as a single planned jump. A single stationary jump is ordinary travel. A long jump uses the fewest records that fit both axes. Each intermediate position lies at an equal fraction of the displacement, rounded to the nearest grid point relative to the start. Ties round away from zero. At least one axis moves in every subdivision. The writer never splits a sew.

DST has no universal trim opcode. Readers that infer a trim after any three jumps can misread long untrimmed travel. For pyembroidery 1.5.1, set `trim_at` to `None` and `clipping` to `False`, then inspect the stationary records. Machine behavior depends on the controller.

## Header and limits

The 512-byte ASCII header uses CR after each field, then byte `1A` and spaces. `LA` is `Magnolia`. `ST` counts all three-byte records including trim records and End. `CO` counts changes after the initial thread. `+X`, `-X`, `+Y`, and `-Y` give the magnitudes reached on each side of the origin, including travel. `AX` and `AY` give the signed final position in DST coordinates. `MX` and `MY` are zero. `PD` is `******`. The header does not store unused canvas margins.

Each canvas axis must span 1 to 2000 steps. Endpoints must lie on or inside the canvas. The writer accepts at most 200000 events and 999 changes. All colors must fit 24 bits. Invalid input returns `Error`, including adjacent planned jumps, a trim directly after a jump, or a trim without a following nonzero jump.

## Reference traces

`uv run tools/check_dst.py` checks embedded hand-traced fixtures against pyembroidery 1.5.1 before it runs the Blood writer in a temporary package. It compares the complete header, records, decoded events, and thread list. The reference starts in black. Coordinates below use plan axes.

| Bytes | Expected event |
| --- | --- |
| `84 A0 97` | Jump to 90, 50 |
| `05 00 03` | Sew to 100, 50 |
| `00 00 03` | Sew again at 100, 50 in the coincident fixture only |
| `00 00 83` three times | Trim at 100, 50 in the trimmed fixtures only |
| `00 01 87 02 01 87 00 01 87` | Jump through 184 and 267 to 351, 50 |
| `00 00 C3` | Change to `#0000FF` |
| `04 00 03` | Sew to 360, 50 |
| `00 00 C3` | Change to `#000000` |
| `05 00 03` | Sew to 370, 50 |
| `00 00 F3` | End |

The return fixture checks diagonal subdivisions, reverse travel, and extents beyond the final position. `blood test` checks signed movement limits, repeated colors, and invalid plans.
