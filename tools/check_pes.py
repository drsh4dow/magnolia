# /// script
# dependencies = ["pyembroidery==1.5.1"]
# ///
"""Run with uv run tools/check_pes.py. No CLI or production filesystem code needed."""

from importlib.metadata import version
from pathlib import Path
from shutil import copy
from subprocess import run
from tempfile import TemporaryDirectory

import pyembroidery as emb
from pyembroidery.EmbThreadPec import get_thread_set

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'pes'
COLORS = [0, 0x0000FF, 0]
TRIM = [
    (90, 50, emb.JUMP), (100, 50, emb.STITCH), (100, 50, emb.TRIM),
    (351, 50, emb.JUMP), (351, 50, emb.COLOR_CHANGE), (360, 50, emb.STITCH),
    (360, 50, emb.COLOR_CHANGE), (370, 50, emb.STITCH), (370, 50, emb.END),
]
TRAVEL = TRIM[:2] + TRIM[3:]
EXTERNAL = TRIM[:4] + [(351, 50, emb.STITCH)] + TRIM[4:]
CUT = '905a9032 0a00 a0fba000 feb002 0900 feb001 0a00 ff'
NO_CUT = '905a9032 0a00 90fb9000 feb002 0900 feb001 0a00 ff'
EXTRA = '905a9032 0a00 a0fba000 0000 feb002 0900 feb001 0a00 ff'


def check(path, colors, events, records, pes_version=6):
    data = path.read_bytes()
    assert data[:8] == (b'#PES0060' if pes_version == 6 else b'#PES0001')
    pec = int.from_bytes(data[8:12], 'little')
    if pes_version == 6:
        assert int.from_bytes(data[88:90], 'little') == len(colors)
        cursor = 90
        for rgb in colors:
            cursor += 1 + data[cursor]  # catalog string
            assert data[cursor:cursor+3] == rgb.to_bytes(3, 'big')
            assert data[cursor+3:cursor+11] == bytes.fromhex('00 0a000000 00 00 00')
            cursor += 11
        assert cursor + 11 == pec
    assert data[pec:pec+3] == b'LA:'
    assert data[pec+48] + 1 == len(colors)
    indices = data[pec+49:pec+49+len(colors)]
    assert all(1 <= n <= 64 for n in indices)
    block = pec + 512
    size = int.from_bytes(data[block+2:block+5], 'little')
    assert data[block+5:block+8] == bytes.fromhex('31 ff f0')
    for axis in range(2):
        values = [e[axis] for e in events]
        start = block + 8 + 2 * axis
        assert int.from_bytes(data[start:start+2], 'little') == max(values) - min(values)
    raw = data[block+16:block+size]
    assert raw == bytes.fromhex(records), (path, raw.hex(' '))
    tail = data[block+size+228*(1+len(colors)):]
    assert tail == (b'\xff' + b' ' * 127 + b'\0\0' if pes_version == 6 else b'')
    pattern = emb.read(str(path))
    assert [t.color & 0xFFFFFF for t in pattern.threadlist] == colors
    assert list(map(tuple, pattern.stitches)) == events, (path, pattern.stitches)
    print('PASS', path.name)
    return indices


def blood_events(colors, events):
    changes = iter(colors[1:])
    for x, y, op in events:
        if op == emb.COLOR_CHANGE:
            yield f'.Change({next(changes)})'
        elif op == emb.TRIM:
            yield '.Trim'
        elif op == emb.END:
            yield '.End'
        else:
            move = {emb.STITCH: 'Sew', emb.JUMP: 'Jump'}[op]
            yield f'.{move}(Point {{ x: {x}, y: {y} }})'


def write_files(tmp, cases):
    for source in ['model.blood', 'pes.blood']:
        copy(ROOT / source, tmp)
    (tmp / 'package.blood').write_text('''Package {
    name: "magnolia"
    version: "0.1.0"
    entry: "magnolia.main"
    caps: [.Fs]
}
''')
    body = ['namespace magnolia', 'pub fn main() needs { std.sys.Fs } fails { std.sys.IoError, Error } {']
    for name, (colors, events, _) in cases.items():
        points = ', '.join(blood_events(colors, events))
        w, h = (2047, 2047) if name == 'limits' else (400, 100)
        body.append(f'    std.sys.Fs.write("{name}.pes", pes(Plan {{ width: {w}, height: {h}, '
                    f'initial: {colors[0]}, events: [{points}], warnings: [] }})?)?')
    body.append('''    let events = Vec.new<Event>()
    for i in 0..200 {
        if i > 0 { events.push(.Change(i.to_u32())) }
        for j in 0..999 { events.push(.Sew(Point { x: 0, y: 0 })) }
    }
    events.push(.End)
    let p = Plan { width: 1, height: 1, initial: 0, events, warnings: [] }
    std.sys.Fs.write("capacity.pes", pes(p)?)?
}''')
    (tmp / 'main.blood').write_text('\n'.join(body) + '\n')
    run(['blood', 'run'], cwd=tmp, check=True)


def main():
    assert version('pyembroidery') == '1.5.1'
    check(FIXTURES / 'pyembroidery-1.5.1-1t.pes', [0, 0x0B3D91, 0], EXTERNAL, EXTRA, 1)
    check(FIXTURES / 'pyembroidery-1.5.1-6t.pes', COLORS, EXTERNAL, EXTRA)
    check(FIXTURES / 'hand-a0.pes', COLORS, TRIM, CUT)
    check(FIXTURES / 'hand-90.pes', COLORS, TRAVEL, NO_CUT)
    cases = {
        'trim': (COLORS, TRIM, CUT),
        'travel': (COLORS, TRAVEL, NO_CUT),
        'coincident': (COLORS, EXTERNAL, EXTRA),
        'collision': ([0x010101, 0x020202, 0x020202], TRIM, CUT),
        'rounding': ([0x12ABCD], [(1, 0, emb.STITCH), (1, 0, emb.STITCH),
                                  (2, 0, emb.STITCH), (2, 0, emb.END)], '0100 0000 0100 ff'),
        'limits': ([0], [(2047, 2047, emb.JUMP), (1983, 1982, emb.STITCH),
                         (2046, 2046, emb.STITCH), (0, 0, emb.JUMP), (0, 0, emb.END)],
                   '97ff97ff 408fbf 3f8040 98029802 ff'),
    }
    with TemporaryDirectory() as temp:
        tmp = Path(temp)
        write_files(tmp, cases)
        for name, case in cases.items():
            hints = check(tmp / f'{name}.pes', *case)
            if name == 'collision':
                assert list(hints) == [20, 20, 20]
                assert get_thread_set()[20].color & 0xFFFFFF == 0
        block = [(0, 0, emb.STITCH)] * 999
        events = (block + [(0, 0, emb.COLOR_CHANGE)]) * 199 + block + [(0, 0, emb.END)]
        stitches = '0000' * 999
        records = (stitches + 'feb002' + stitches + 'feb001') * 99 + stitches + 'feb002' + stitches + 'ff'
        check(tmp / 'capacity.pes', list(range(200)), events, records)


if __name__ == '__main__':
    main()
