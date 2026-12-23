# Magnolia

Magnolia is a planned automatic embroidery digitizer written in Blood. The goal is to turn a PNG into stitches without manual tracing or a choice of drawing modes.

**Status:** The current program prints `hello from magnolia`. It doesn't generate embroidery files yet.

The planned command takes a PNG, the full canvas width in millimeters, and an output path:

```sh
magnolia digitize flower.png --width 80mm -o flower.pes
```

The [proposed digitizer specification](docs/digitizer.md) describes how to combine outlines, fills, and shading in one editable design, then generate stitches at the requested size. PES comes first. DST will use the same stitches and include a separate list of threads in sewing order. Generating and checking files won't require an embroidery machine.
