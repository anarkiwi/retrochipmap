"""Machine files outside the package, and the ones refused."""

from types import SimpleNamespace

import pytest

from retrochipmap import load, machine

BOARD = """
source = "test"
cpu = "6809"
regions = [[0x8000, 0x10000, "ROM"]]
chips = [
  { chip = "sid", name = "SID", select = [0xFFE0, 0x1040] },
  { chip = "uart", name = "UART", select = [0xFFF0, 0x2000] },
]

[chip.uart]
size = 2
registers = [{ at = 0, names = "CONTROL DATA" }]
"""


def _load(tmp_path, text):
    path = tmp_path / "board.toml"
    path.write_text(text)
    return load(path)


def test_board(tmp_path):
    board = _load(tmp_path, BOARD)
    assert board.name == "board" and board.cpu.byte_order == "big" and board.banking is None
    assert board.resolve("memory", 0x1058, "write").name == "SID_MODE_VOL"
    assert board.resolve("memory", 0x200F, "read").name == "UART_DATA"
    assert board.spaces["memory"].volatile == ((0x1040, 0x1060), (0x2000, 0x2010))
    assert board.spaces["memory"].devices.reg(0x105B).ctrl == 0x1052


@pytest.mark.parametrize(
    "old,new",
    [
        ("cpu", "colour = 1\ncpu"),
        ('"6809"', '"6808"'),
        ('chip = "uart"', 'chip = "none"'),
        ('name = "UART"', 'name = "SID"'),
        ('name = "UART"', 'name = "UART", space = "disk"'),
        ('name = "UART"', 'name = "UART", only = "DATA"'),
        ("0xFFF0, 0x2000", "0xFFF0, 0x2001"),
        ("0xFFF0, 0x2000", "0xFFFF, 0x2000"),
        ("0xFFF0, 0x2000", "0xFFE0, 0x1040"),
        ("0x8000, 0x10000", "0x8000, 0x8000"),
        ("size = 2", "size = 3"),
        ("size = 2", "size = 1"),
        ("size = 2", "size = 2\nvolts = 5"),
        ("DATA", "DATA STATUS"),
        ("at = 0, ", "at = 0, mask = 1, "),
        ("size = 2", 'size = 2\nread = [{ at = 0, names = "STATUS" }]'),
        ("size = 2", 'size = 2\nindexed = { select = "CONTROL", data = "NONE", names = "A" }'),
        ("size = 2", 'size = 2\nreads = [{ at = 2, kind = "latch" }]'),
        (
            "size = 2",
            'size = 2\nreads = [{ at = 0, count = 2, kind = "latch" }, { at = 1, kind = "latch" }]',
        ),
        ("size = 2", 'size = 2\nreads = [{ at = 0, kind = "latch", live = 1 }]'),
        ("size = 2", 'size = 2\nreads = [{ at = 0, kind = "rule", rule = "none" }]'),
        ("size = 2", 'size = 2\nreads = [{ at = 0, kind = "latch", rule = "cia_icr" }]'),
        ("size = 2", 'size = 2\nreads = [{ at = 0, kind = "other" }]'),
        ("size = 2", "size = 2\nfields = { DATA = { HIGH = 0xF0, LOW = 0x1F } }"),
        ("size = 2", "size = 2\nfields = { DATA = { NONE = 0 } }"),
        ("size = 2", "size = 2\nfields = { STATUS = { HIGH = 0xF0 } }"),
        ("size = 2", 'size = 2\ngroups = [{ at = 0, stride = 1, count = 1, names = "A B" }]'),
        ("size = 2", 'size = 2\ngroups = [{ at = 1, stride = 1, count = 1, names = "A" }]'),
        (
            "size = 2",
            'size = 2\nparts = [{ name = "V", width = 20, lo = "DATA", hi = "DATA", low_bits=8 }]',
        ),
        (
            "size = 2",
            'size = 2\nparts = [{ name = "V", width = 9, lo = "DATA", hi = "DATA", low_bits = 8 }]',
        ),
    ],
)
def test_refused(tmp_path, old, new):
    assert old in BOARD
    with pytest.raises(ValueError):
        _load(tmp_path, BOARD.replace(old, new))


DECODED = """
source = "test"
cpu = "z80"
chips = [{ chip = "io", name = "IO", space = "port", select = [0x00F0, 0x0010] }]

[chip.io]
size = 4
read = [{ at = 0, mask = 1, names = "STATUS" }]
write = [{ at = 0, names = "CONTROL DATA" }]
"""


def test_directions(tmp_path):
    board = _load(tmp_path, DECODED)
    assert board.resolve("port", 0x1216, "read").name == "IO_STATUS"
    assert board.resolve("port", 0x1216, "write") is None
    assert board.resolve("port", 0xFF11, "write").name == "IO_DATA"
    assert (0x10, 0x13) in board.spaces["port"].volatile


@pytest.mark.parametrize(
    "old,new",
    [
        ("size = 4", 'size = 4\nboth = [{ at = 2, mask = 2, names = "AGAIN" }]'),
        ('name = "IO"', 'name = "IO", only = "NONE"'),
        ("at = 0, mask = 1", "at = 2, mask = 1"),
    ],
)
def test_refused_decoding(tmp_path, old, new):
    with pytest.raises(ValueError):
        _load(tmp_path, DECODED.replace(old, new))


def test_refused_banking(tmp_path):
    banking = (
        "\n[banking]\ndirection = 0\ndata = 1\nmask = {}\nreset = [0, 0]\n"
        "windows = [{{ at = [0, 1], regions = [{}] }}]\n"
    )
    for mask, regions in ((2, '"a", "b", "c"'), (1, '"a"')):
        with pytest.raises(ValueError):
            _load(tmp_path, BOARD + banking.format(mask, regions))


def test_unknown_machine():
    with pytest.raises(ValueError, match="no packaged"):
        machine("pdp8")


def _access(direction, role="data"):
    return SimpleNamespace(direction=direction, role=role)


def test_observer_follows_selections():
    events = []
    visit = machine("spectrum128").observe(events.append)
    for address, direction, value in (
        (0xBFFD, "write", 1),
        (0xFFFD, "write", 7),
        (0xBFFD, "write", 0x38),
        (0xFFFD, "read", 0x38),
        (0xFFFD, "write", 99),
        (0xBFFD, "write", 2),
    ):
        visit(None, _access(direction, "port"), address, value)
    visit(None, None, 0, 0)
    visit(None, _access("fetch"), 0, 0)
    visit(None, _access("write"), 0x4000, 0)
    assert [event.name for event in events] == [
        "AY_DATA",
        "AY_SELECT",
        "AY_MIXER",
        "AY_MIXER",
        "AY_SELECT",
        "AY_DATA",
    ]
    assert events[2][:4] == ("port", 0xBFFD, "write", 0x38)
