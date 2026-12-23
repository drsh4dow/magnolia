# PES stitch-only profile

`magnolia.pes(plan)` returns a `Vec<u8>` or fails with `Error`. It writes
`#PES0060` with an ordered custom RGB thread chart and an embedded PEC
stitch stream. This is the stitch-only layout called `6t` by pyembroidery
1.5.1. It has no editable objects. The thumbnail slots are blank.

## What the fixtures establish

Run `uv run tools/check_pes.py` with Blood 0.0.19. The script pins
pyembroidery 1.5.1, checks the files in `tests/pes/`, then calls the Blood
writer in a temporary package. It compares the raw records to hand traces
and the reader's full event and RGB lists to the expected plan.

The two `pyembroidery-1.5.1-*.pes` files come from
`pyembroidery.PesWriter.write(pattern, file, {'version': version})` with
`version` set to `1t` and `6t`. The source was an `EmbPattern` with three
`EmbThread` entries, black, blue, black, and the absolute `TRIM` stitch
list in the check script. Neither file comes from Magnolia.

| File | Decoded threads in order | Decoded events |
| --- | --- | --- |
| `pyembroidery-1.5.1-1t.pes` | `000000 0B3D91 000000` | Extra sew at (351,50) before the first change |
| `pyembroidery-1.5.1-6t.pes` | `000000 0000FF 000000` | Same extra sew |
| `hand-a0.pes` | `000000 0000FF 000000` | Exact trim trace below |
| `hand-90.pes` | `000000 0000FF 000000` | Same trace without the trim |

The v1 fixture loses the requested blue because it uses PEC indices
20, 21, 20. The v6 reader uses one RGB entry per block. For `hand-a0.pes`,
remove the extra `00 00` sew before `FE B0 02` in the external v6 file
and change the stitch block length at byte 651 from 39 to 37.
For `hand-90.pes`, also replace `A0 FB A0 00` with `90 FB 90 00`.
Offsets start at zero. Both hand traces decode without an extra penetration.

## Record conventions

Positions start at the canvas top left, (0,0). A step is 0.1 mm. Positive x
moves right and positive y moves down. Each movement is one record of
signed x and y deltas. There is no translation, subdivision, or implicit
trim. A zero-length sew remains a penetration.

| Hex bytes | Event and absolute endpoint |
| --- | --- |
| `90 5A 90 32` | Jump to (90,50) |
| `0A 00` | Sew to (100,50) |
| `A0 FB A0 00` | Trim at (100,50), then jump to (351,50) |
| `FE B0 02` | Change to blue at (351,50) |
| `09 00` | Sew to (360,50) |
| `FE B0 01` | Change to black at (360,50) |
| `0A 00` | Sew to (370,50) |
| `FF` | End at (370,50). The next byte is zero in the first thumbnail. |

Each sew axis in -64..63 uses seven-bit two's complement. Other axes use
big-endian words with a signed 12-bit displacement. The high nibble is
`8` for a long sew axis, `9` for jump, or `A` for trim plus jump. Both
jump axes always carry the flag. Changes alternate `02`, `01` as above.

The little-endian 32-bit value at byte 8 points to `LA:` at offset P.
The little-endian 16-bit count at byte 88 precedes the thread entries.
Each has a length-prefixed catalog number, three RGB bytes, a zero,
the little-endian 32-bit custom type 10, and three empty strings. Catalog
numbers use the one-based block position. This keeps adjacent equal RGBs
as changes in readers that interpret duplicate thread entries as stops.

P+48 holds the number of changes. The next bytes give one legacy PEC hint
per block. Hints use the nearest of the 64 PEC colors by squared RGB
distance, with ties going to the lower index. Palette values follow
`pyembroidery.EmbThreadPec.get_thread_set()` in 1.5.1. Readers that ignore
the PES chart cannot recover exact RGB. The collision check maps `010101`
and `020202` to hint 20 and verifies that the v6 reader retains both RGBs.

The stitch block starts at P+512. Its little-endian 24-bit length at P+514
includes the 16-byte block header and final `FF`. Width and height at
P+520 and P+522 are the spans of movement endpoints in steps. They do not
encode transparent margins. Records start at P+528. The block precedes
one 228-byte thumbnail slot for the design and one per thread block,
then the empty `6t` addendum.

## Limits

The writer accepts 1..2047 steps per canvas axis, in-bounds endpoints,
24-bit RGB, at most 200 thread blocks, and at most 200,000 events. The
plan needs a sew and one final End. A trim must immediately precede a
jump. The writer rejects other trims rather than inventing movement.
The capacity check reads back all 200,000 events across 200 blocks.
The limits describe the file profile, not a machine or hoop.
