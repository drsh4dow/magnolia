# PNG decoder

`magnolia.decode_png(data: [u8], limits: DecodeLimits) -> Raster` needs no filesystem or other services. It fails with `magnolia.Error` on invalid image data or exceeded limits.

The raster contains straight-alpha RGBA8 bytes in row order, starting at the top left. The decoder supports grayscale at 1, 2, 4, 8, or 16 bits, indexed color at 1, 2, 4, or 8 bits, and RGB, grayscale with alpha, and RGBA at 8 or 16 bits. It supports all five row filters and Adam7. For animated PNG files it reads only the default image in IDAT.

Palette lookup and transparency comparisons use the original samples. Unlisted palette entries are opaque. Transparent pixels retain their RGB. Each channel rounds to the nearest integer after scaling by `255 / source_maximum`. Gamma, profiles, background hints, and other ancillary metadata do not alter the result.

## Limits and validation

`DecodeLimits {}` sets the production ceilings. Callers can lower each limit.

| Resource | Ceiling |
| --- | ---: |
| Encoded input passed to the decoder | 64 MiB |
| Width or height | 4,096 pixels |
| Canvas area | 16,777,216 pixels |
| Decompressed scanlines | 135,266,304 bytes |
| DEFLATE blocks | 1,000,000 |

The encoded limit applies to the supplied slice. A caller that reads a file must separately bound that read. The decoder checks dimensions before it collects IDAT data. It sums the packed rows and filter bytes of all nonempty passes before inflation. That exact size caps zlib output. Both shorter and longer outputs fail. The decoder allocates the four-byte-per-pixel raster only after inflation succeeds.

The decoder always returns the original dimensions and samples. For canvases over 4,000,000 pixels, `trace` fits the artwork into that tracing budget before finding regions. It scales both axes together and rounds each dimension down. Each new pixel averages the area of the source pixels it covers. Alpha weights the color contribution, so hidden colors cannot bleed into the foreground. The warning gives both dimensions. Region selection and detail locations refer to the reduced canvas.

The decoder checks chunk lengths, CRCs including ancillary chunks, the order of critical chunks and transparency data, palette indices, and the zlib checksum. It rejects unknown critical chunks. It does not interpret or validate the contents of unrelated ancillary chunks.

## Dependencies and checks

The package has no external dependencies. Blood 0.0.19 provides `std.hash.crc32` and `std.compress.deflate.inflate_zlib`. The latter checks the zlib header, rejects preset dictionaries, bounds output with `Options.max_out`, and requires an exact trailer with a matching Adler-32.

Blood's optional `image` package at tag `v0.0.19` returned `0 0 255 255` in `.Libpng` mode for the RGBA16 pixel `129 255 65280 65406`. Its high-byte conversion loses the low bits needed for rounding. Magnolia omits that dependency. The `blood test` fixture in [png.blood](../png.blood) expects `1 1 254 254`.

`uv run tools/check_png.py` builds a temporary Blood entry and checks all output samples against PyPNG 0.20220715.0. It also checks a hand-calculated transparency key, binary file I/O for bytes 0 through 255, malformed files, and expansion limits. Python and PyPNG are development tools only.
