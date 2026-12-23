# /// script
# dependencies = ["pyembroidery==1.5.1"]
# ///
"""Run with uv run tools/check_dst.py. No installed Magnolia or PNG needed."""

from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tempfile

from pyembroidery import COLOR_CHANGE, END, JUMP, STITCH, DstReader, EmbPattern

ROOT = Path(__file__).resolve().parents[1]
STOP = bytes.fromhex("0000c3")
FINISH = bytes.fromhex("0000f3")
ZERO = bytes.fromhex("000083")
THREADS = b"#000000\n#0000FF\n#000000\n"

# Hand-traced reference records. The three moving jumps add 84, 83 and 84.
START = bytes.fromhex("84a097 050003")
TRAVEL = bytes.fromhex("000187 020187 000187")
TAIL = bytes.fromhex("0000c3 040003 0000c3 050003 0000f3")
HEADER = (
    b"LA:Magnolia        \rST:%7d\rCO:  2\r+X:  370\r-X:    0\r+Y:    0\r-Y:   50\r"
    b"AX:+  370\rAY:-   50\rMX:+    0\rMY:+    0\rPD:******\r\x1a"
)


def decode(data):
    """Compare raw commands to a reader with speculative trims disabled."""
    assert len(data) > 512 and (len(data) - 512) % 3 == 0
    records = [data[i:i + 3] for i in range(512, len(data), 3)]
    assert records[-1] == FINISH and FINISH not in records[:-1]
    pattern = EmbPattern()
    DstReader.read(BytesIO(data), pattern, {"trim_at": None, "clipping": False})
    assert len(pattern.stitches) == len(records)
    x = y = 0
    for record, (nx, ny, op) in zip(records, pattern.stitches):
        if op in (END, COLOR_CHANGE):
            assert record == (STOP if op == COLOR_CHANGE else FINISH)
            assert (nx, ny) == (x, y)
        else:
            assert record[2] & 0xC3 == {JUMP: 0x83, STITCH: 3}[op]
            assert all(b & (b >> 1) & 0x55 == 0 for b in record[:2])
            assert record[2] & (record[2] >> 1) & 0x14 == 0
            assert abs(nx - x) <= 121 and abs(ny - y) <= 121
        x, y = nx, ny
    return [tuple(s) for s in pattern.stitches]


def witness(trim, coincident):
    events = [".Jump(Point { x: 90, y: 50 })", ".Sew(Point { x: 100, y: 50 })"]
    trace = [(90, 50, JUMP), (100, 50, STITCH)]
    records = START
    if coincident:
        events.append(events[-1])
        trace.append(trace[-1])
        records += bytes.fromhex("000003")
    if trim:
        events.append(".Trim")
        trace.extend([(100, 50, JUMP)] * 3)
        records += ZERO * 3
    events.extend([".Jump(Point { x: 351, y: 50 })", ".Change(255)",
                   ".Sew(Point { x: 360, y: 50 })", ".Change(0)",
                   ".Sew(Point { x: 370, y: 50 })", ".End"])
    trace.extend([(184, 50, JUMP), (267, 50, JUMP), (351, 50, JUMP),
                  (351, 50, COLOR_CHANGE), (360, 50, STITCH),
                  (360, 50, COLOR_CHANGE), (370, 50, STITCH), (370, 50, END)])
    reference = (HEADER % len(trace)).ljust(512) + records + TRAVEL + TAIL
    assert decode(reference) == trace
    return events, reference, trace


def driver(cases):
    calls = []
    for name, events in cases.items():
        calls.append(f'    save("{name}", [{", ".join(events)}])?')
    return '''namespace magnolia

fn save(name: str, move events: Vec<Event>) needs { std.sys.Fs } fails { Error, std.sys.IoError } {
    let file = dst(Plan { width: 400, height: 100, initial: 0, events, warnings: [] })?
    std.sys.Fs.write("$name.dst", file.bytes)?
    std.sys.write_text("$name.dst.threads.txt", file.threads)?
}

pub fn main() needs { std.sys.Fs } fails { Error, std.sys.IoError } {
''' + "\n".join(calls) + "\n}\n"


def check(directory):
    references = {"trim": witness(True, False), "plain": witness(False, False),
                  "coincident": witness(True, True)}
    cases = {key: value[0] for key, value in references.items()}
    cases["return"] = [".Jump(Point { x: 0, y: 0 })", ".Sew(Point { x: 121, y: 100 })",
                       ".Jump(Point { x: 400, y: 0 })", ".Change(0xABCDEF)",
                       ".Sew(Point { x: 279, y: 100 })", ".Jump(Point { x: 0, y: 0 })",
                       ".Sew(Point { x: 0, y: 0 })", ".End"]
    for name in ("dst.blood", "model.blood"):
        shutil.copyfile(ROOT / name, directory / name)
    (directory / "package.blood").write_text(
        'Package { name: "magnolia", version: "0.1.0", entry: "magnolia.main", caps: [.Fs] }\n')
    (directory / "main.blood").write_text(driver(cases))
    subprocess.run(["blood", "run"], cwd=directory, check=True)
    for name, (_, expected, trace) in references.items():
        data = (directory / f"{name}.dst").read_bytes()
        assert data[:512] == expected[:512], (name, data[:125])
        assert data[512:] == expected[512:], (name, data[512:].hex(" "))
        assert decode(data) == trace
        assert (directory / f"{name}.dst.threads.txt").read_bytes() == THREADS
    data = (directory / "return.dst").read_bytes()
    assert b"+X:  400\r-X:    0\r+Y:    0\r-Y:  100\rAX:+    0\rAY:+    0\r" in data[:512]
    assert decode(data) == [
        (0, 0, JUMP), (121, 100, STITCH), (214, 67, JUMP), (307, 33, JUMP),
        (400, 0, JUMP), (400, 0, COLOR_CHANGE), (279, 100, STITCH),
        (186, 67, JUMP), (93, 33, JUMP), (0, 0, JUMP), (0, 0, STITCH), (0, 0, END)]
    assert (directory / "return.dst.threads.txt").read_bytes() == b"#000000\n#ABCDEF\n"


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python -O: assertions are required")
    with tempfile.TemporaryDirectory() as temp:
        check(Path(temp))
    print("DST: hand traces, headers, raw records, reader events and threads passed")
