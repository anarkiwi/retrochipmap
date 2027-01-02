"""The Z-machine format against the Standard's own examples and rules, stated independently."""

from pathlib import Path
import struct

import pytest

from retrochipmap import ZKind, export
from retrochipmap import zmachine as z
from tools import zmachine as source, zstories

STANDARD = [row for row in z.OPCODES if not row.flags & z.OP_INFOCOM]


@pytest.mark.parametrize(
    "number,packed,offset,address",
    [
        (1, 0x1234, 7, 0x2468),
        (3, 0x8000, 7, 0x10000),
        (4, 0x1234, 7, 0x48D0),
        (5, 0xFFFF, 7, 0x3FFFC),
        (6, 0x0100, 0x0200, 0x1400),
        (7, 0xFFFF, 0x1000, 0x47FFC),
        (8, 0xFFFF, 7, 0x7FFF8),
    ],
)
def test_packed_addresses(number, packed, offset, address):
    """S 1.2.3: 2P, 4P, 4P + 8 times the offset word, 8P."""
    assert z.version(number).address(packed, offset) == address


@pytest.mark.parametrize("number,words", [(3, "38a5 94a5"), (4, "38a5 14a5 94a5")])
def test_dictionary_form_of_i(number, words):
    """S 3.7: "i" is 14 and pads of 5, in 6 Z-characters to version 3 and 9 after. The words
    the Standard prints begin $48a5, which has 18 for its 14."""
    form = z.version(number)
    assert form.alphabet.index(b"i") + z.ZCHAR_LETTER == 14
    codes = [form.alphabet.index(b"i") + z.ZCHAR_LETTER] + [z.ZCHAR_PAD] * (form.word_zchars - 1)
    packed = [a << 10 | b << 5 | c for a, b, c in zip(*[iter(codes)] * 3)]
    packed[-1] |= z.TEXT_END
    assert struct.pack(f">{len(packed)}H", *packed).hex(" ", 2) == words
    assert form.word_bytes == len(packed) * 2


def test_alphabets():
    """S 3.5.3 and 3.5.4: Z-character 12 of A1 is G, and only version 1 has "<" and no new-line."""
    late, first = z.version(2).alphabet, z.version(1).alphabet
    assert late[26 + 12 - z.ZCHAR_LETTER] == ord("G") == 71
    assert late[52 + z.ZCHAR_NEWLINE - z.ZCHAR_LETTER] == z.ZSCII_NEWLINE == 13
    assert b"<" in first and b"<" not in late and b"\r" not in first
    assert first[:52] == late[:52] and first[53:73] == late[54:74] == b"0123456789.,!?_#'\"/\\"
    assert {len(form.alphabet) for form in z.VERSIONS} == {78}
    assert [form.alphabet is late for form in z.VERSIONS] == [False] + [True] * 7


def test_text_rules_by_version():
    """S 3.2.2, 3.3 and 3.8.5.3."""
    assert [form.shift_lock for form in z.VERSIONS] == [True, True] + [False] * 6
    assert [form.abbreviations for form in z.VERSIONS] == [0, 32] + [96] * 6
    assert [ord(z.UNICODE[code - z.ZSCII_EXTRA_BASE]) for code in (155, 161, 220, 223)] == [
        0xE4,
        0xDF,
        0x153,
        0xBF,
    ]
    assert z.ZSCII_EXTRA_BASE + len(z.UNICODE) == 224 <= z.ZSCII_EXTRA_END == 252


@pytest.mark.parametrize(
    "number,entry,first,attributes,highest,properties,longest",
    [(1, 9, 62, 32, 255, 31, 8), (3, 9, 62, 32, 255, 31, 8), (4, 14, 126, 48, 65535, 63, 64)],
)
def test_object_shape(number, entry, first, attributes, highest, properties, longest):
    """S 12.2 to 12.4."""
    form = z.version(number)
    assert (form.entry_bytes, form.defaults_bytes, form.attributes) == (entry, first, attributes)
    assert (form.objects, form.properties, form.property_bytes) == (highest, properties, longest)
    assert z.version(8)[7:11] == z.version(4)[7:11]


def test_lengths_and_routines():
    """S 1.1.4, 5.2.1, 5.4 and 11.1.6."""
    assert [form.length_scale for form in z.VERSIONS] == [2, 2, 2, 4, 4, 8, 8, 8]
    assert [form.kilobytes for form in z.VERSIONS] == [128] * 3 + [256] * 2 + [512] * 3
    assert [form.local_values for form in z.VERSIONS] == [True] * 4 + [False] * 4
    assert [form.number for form in z.VERSIONS if form.packed_main] == [6]
    assert [form.number for form in z.VERSIONS if form.own_tables] == [5, 6, 7, 8]
    assert [form.number for form in z.VERSIONS] == list(range(1, 9))
    for number in (0, 9):
        with pytest.raises(ValueError):
            z.version(number)


def test_header():
    """S 11.1: fields do not overlap and fill no more than the header."""
    fields = {name: (at, size, first) for name, at, size, first in z.HEADER_FIELDS}
    assert fields["SERIAL"] == (0x12, 6, 2) and fields["ROUTINES_OFFSET"] == (0x28, 2, 6)
    assert (z.HEADER_LENGTH, z.HEADER_CHECKSUM, z.HEADER_ALPHABET) == (0x1A, 0x1C, 0x34)
    assert (z.HEADER_STRINGS_OFFSET, z.HEADER_EXTENSION, z.HEADER_FLAGS2) == (0x2A, 0x36, 0x10)
    spans = sorted((at, at + size) for at, size, _ in fields.values())
    assert all(end <= start for (_, end), (start, _) in zip(spans, spans[1:]))
    assert spans[-1][1] <= z.HEADER_BYTES == 64 and z.EXTENSION_UNICODE == 3
    assert (z.FLAGS1_STATUS_TIME, z.FLAGS1_TIMED_INPUT, z.FLAGS2_MENUS) == (0x02, 0x80, 0x100)
    assert (z.FLAGS2_TRANSCRIPT, z.FLAGS2_UNDO, z.FLAGS3_TRANSPARENCY) == (0x01, 0x10, 0x01)


@pytest.mark.parametrize(
    "number,kind,at,name,store,branch",
    [
        (1, ZKind.ZERO, 5, "save", False, True),
        (4, ZKind.ZERO, 5, "save", True, False),
        (5, ZKind.ZERO, 5, None, False, False),
        (5, ZKind.EXT, 0, "save", True, False),
        (3, ZKind.VAR, 0, "call", True, False),
        (4, ZKind.VAR, 0, "call_vs", True, False),
        (4, ZKind.ONE, 15, "not", True, False),
        (5, ZKind.ONE, 15, "call_1n", False, False),
        (8, ZKind.VAR, 24, "not", True, False),
        (4, ZKind.ZERO, 9, "pop", False, False),
        (5, ZKind.ZERO, 9, "catch", True, False),
        (5, ZKind.VAR, 9, "pull", False, False),
        (6, ZKind.VAR, 9, "pull", True, False),
        (7, ZKind.VAR, 9, "pull", False, False),
        (4, ZKind.VAR, 4, "sread", False, False),
        (5, ZKind.VAR, 4, "aread", True, False),
        (2, ZKind.ZERO, 12, None, False, False),
        (3, ZKind.ZERO, 12, "show_status", False, False),
        (4, ZKind.ZERO, 12, None, False, False),
        (2, ZKind.ZERO, 13, None, False, False),
        (3, ZKind.ONE, 1, "get_sibling", True, True),
        (4, ZKind.VAR, 23, "scan_table", True, True),
        (6, ZKind.EXT, 6, "picture_data", False, True),
        (8, ZKind.EXT, 6, None, False, False),
        (5, ZKind.EXT, 12, "check_unicode", True, False),
        (3, ZKind.TWO, 0, None, False, False),
    ],
)
def test_opcodes_that_change(number, kind, at, name, store, branch):
    """S 14, by the rows whose meaning a version changes."""
    row = z.opcode(number, kind, at)
    assert (row and row.name) == name
    flags = row.flags if row else 0
    assert (bool(flags & z.OP_STORE), bool(flags & z.OP_BRANCH)) == (store, branch)


def test_opcode_table_rules():
    """S 14.1 counts 119 opcodes, S 4.4.3.1 and 4.8 name those with wide types and text."""
    assert len({(row.kind, row.number) for row in STANDARD}) == 119
    limits = {ZKind.TWO: 32, ZKind.ONE: 16, ZKind.ZERO: 16, ZKind.VAR: 32, ZKind.EXT: 256}
    assert all(0 <= row.number < limits[row.kind] and row.first <= row.last for row in z.OPCODES)

    def named(bit):
        return {(row.name, row.kind, row.number) for row in z.OPCODES if row.flags & bit}

    assert named(z.OP_WIDE) == {("call_vs2", ZKind.VAR, 12), ("call_vn2", ZKind.VAR, 26)}
    assert named(z.OP_TEXT) == {("print", ZKind.ZERO, 2), ("print_ret", ZKind.ZERO, 3)}
    assert {name for name, _, _ in named(z.OP_READS | z.OP_WRITES)} == set(
        "inc dec inc_chk dec_chk store pull load".split()
    )
    assert min(row.first for row in STANDARD if row.kind == ZKind.EXT) == 5
    assert z.OPS == tuple(dict.fromkeys(row.name for row in z.OPCODES)) and len(z.OPS) == 120


def test_versions_7_and_8_are_5():
    """S 1 remarks, and an opcode of version 6 is of no other."""

    def table(number):
        return [(row.name, *row[1:3], row.flags) for row in z.encodings(number)]

    assert table(7) == table(8) == table(5)
    only = {row.name for row in z.encodings(6)} - {row.name for row in z.encodings(5)}
    assert {"draw_picture", "make_menu", "pop_stack"} <= only and len(only) == 18
    assert [row.kind for row in z.encodings(5, "save")] == [ZKind.EXT]
    assert [(row.kind, row.number) for row in z.encodings(1, "not")] == [(ZKind.ONE, 15)]


def test_opcodes_as_transcribed():
    """S 14 for versions 3 to 8, transcribed apart from the table, with what follows each."""
    lines = (Path(__file__).parent / "zmachine_opcodes.tsv").read_text("ascii").splitlines()[1:]
    found = {}
    for kind, number, first, last, name, flags in (line.split("\t") for line in lines):
        for version in range(int(first), int(last) + 1):
            found[version, source.KINDS[kind], int(number)] = (name, flags.strip("-"))
    letters = (("S", z.OP_STORE), ("B", z.OP_BRANCH), ("T", z.OP_TEXT))
    table = {
        (version, row.kind, row.number): (
            row.name,
            "".join(letter for letter, bit in letters if row.flags & bit),
        )
        for version in range(3, 9)
        for row in z.encodings(version)
        if row.kind != ZKind.EXT or version >= 5
    }
    assert table == found and len(found) == 556


def test_what_infocom_did():
    rows = {(row.name, row.kind, row.number, row.first, row.last) for row in z.OPCODES}
    assert rows - {row[:5] for row in STANDARD} == {
        ("pop", ZKind.EXT, 21, 4, 4),
        ("sound_effect", ZKind.VAR, 21, 3, 4),
    }


def test_export(capsys):
    assert export.main(["zmachine", "--format", "c", "HEADER_OBJECTS", "OP_BRANCH"]) == 0
    lines = capsys.readouterr().out.splitlines()[1:]
    assert lines == ["#define HEADER_OBJECTS 0xA", "#define OP_BRANCH 0x2"]


@pytest.mark.parametrize(
    "change",
    [
        lambda table: table["versions"].pop("kilobytes"),
        lambda table: table["versions"]["link_bytes"].pop(),
        lambda table: table["opcodes"]["rows"].append(["nop", "2OP", 1, 8, 8, ""]),
        lambda table: table["opcodes"]["rows"].append(["nop", "3OP", 0, 1, 8, ""]),
        lambda table: table["opcodes"]["rows"].append(["nop", "2OP", 0, 1, 8, "stores"]),
        lambda table: table.update(extra=1),
    ],
)
def test_refused_tables(monkeypatch, change):
    table = source.packaged("zmachine.toml")
    change(table)
    monkeypatch.setattr(source, "packaged", lambda _name: table)
    with pytest.raises(ValueError):
        source.load()


def _story():
    """A story of version 3 with two objects, two words, a call, a print and a string."""
    data = bytearray(0x182)
    words = {0x04: 0x170, 0x06: 0x170, 0x08: 0x160, 0x0A: 0x102, 0x0C: 0x15A, 0x0E: 0x160}
    words |= {0x18: 0x40, 0x1A: len(data) // 2, 0x100: 0x94A5}
    words |= {at: 0x80 for at in range(0x40, 0x100, 2)}
    for at, value in words.items():
        struct.pack_into(">H", data, at, value)
    data[0] = 3
    data[0x140:0x152] = bytes.fromhex("00000000 000002 0152 00000000 010000 0158")
    data[0x152:0x15A] = bytes.fromhex("01 98a5 0501 00 00 00")
    data[0x160:0x16C] = bytes.fromhex("00 04 0002 18a594a5 1ca594a5")
    data[0x170:0x182] = bytes.fromhex("e03f00be00 b298a5 8d00c0 ba 010000b0 98a5")
    struct.pack_into(">H", data, 0x1C, sum(data[0x40:]) & 0xFFFF)
    return data


def test_a_story_fits():
    seen, wrong = zstories.check(bytes(_story()))
    assert not wrong
    facts = {key: count for key, count in seen.items() if isinstance(key, str)}
    assert facts == {
        "length": 1,
        "checksum": 1,
        "words": 2,
        "ended": 2,
        "distinct": 2,
        "descending": 2,
        "objects": 2,
    }
    names = sorted(row.name for row in seen if not isinstance(row, str))
    assert names == ["call", "print", "print_paddr", "quit", "rtrue"]


@pytest.mark.parametrize(
    "at,value,complaint",
    [
        (0x1B, 0xFF, "sized: the length does not fit the file"),
        (0x164, 0x1D, "worded: the dictionary is not in order"),
        (0x164, 0x98, "worded: a word ends before its text does"),
        (0x161, 0x03, "worded: dictionary entries are shorter than their text"),
        (0x14D, 0x00, "linked: object 1 is not a parent"),
        (0x145, 0x07, "linked: object 1 has a wild link"),
        (0x152, 0x02, "linked: object 1 has a wrong name"),
        (0x17B, 0xBE, "coded: 17b: no opcode ZERO:14"),
        (0x17C, 0x10, "coded: 17c: not a routine"),
        (0x179, 0xF0, "coded: unpack_from"),
        (0x000, 0x09, "no header"),
    ],
)
def test_a_story_that_does_not_fit(at, value, complaint):
    data = _story()
    data[at] = value
    _, wrong = zstories.check(bytes(data))
    assert len(wrong) == 1 and wrong[0].startswith(complaint)


def test_stories_of_a_directory(tmp_path, capsys):
    (tmp_path / "good.z3").write_bytes(_story())
    assert zstories.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("version 3: ") and "instructions=5 unreached=add and " in out
    bad = _story()
    bad[0x17B] = 0xBE
    (tmp_path / "bad.z3").write_bytes(bad)
    assert zstories.main([str(tmp_path / "bad.z3")]) == 1
    assert "bad.z3: coded: 17b: no opcode ZERO:14" in capsys.readouterr().out


@pytest.mark.parametrize(
    "number,words,text",
    [
        (1, [0x08C1, 0x1804, 0x9C67], b"A\ra Bb"),
        (2, [0x08C1, 0x1804, 0x9C67], b"Ax Bb"),
        (3, [0x08C1, 0x1804, 0x9C67], b"yx Bz"),
        (5, [0x14C1, 0x14A7, 0x94A5], b"%\r"),
    ],
)
def test_text_by_version(number, words, text):
    """S 3.2.2 to 3.5.2: the shifts, locks, abbreviations and new-lines a version reads."""
    data = bytearray(0x200)
    data[0] = number
    struct.pack_into(">3H", data, 0x100, *words)
    struct.pack_into(">H", data, z.HEADER_ABBREVIATIONS, 0x40)
    for entry, (at, word) in {6: (0x120, 0xF4A5), 38: (0x122, 0xF8A5), 71: (0x124, 0xFCA5)}.items():
        struct.pack_into(">H", data, 0x40 + 2 * entry, at // 2)
        struct.pack_into(">H", data, at, word)
    assert zstories.Story(bytes(data)).text(0x100) == (list(text), 0x106)
