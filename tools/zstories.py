"""Check the Z-machine format against story files: ``python -m tools.zstories PATH...``."""

import argparse
from collections import Counter
from pathlib import Path
import struct
import sys
import time

from retrochipmap import zmachine as z
from retrochipmap.ztypes import ZKind

ALPHABET_BYTES = 78


class Wrong(ValueError):
    """A story does not have the shape the format gives it."""


def need(truth, what):
    if not truth:
        raise Wrong(what)


class Story:
    """A story file's bytes, read as its version's format says."""

    def __init__(self, data):
        need(len(data) >= z.HEADER_BYTES and 1 <= data[0] <= len(z.VERSIONS), "no header")
        self.data, self.format = data, z.version(data[0])
        own = self.format.own_tables
        extension = self.word(z.HEADER_EXTENSION) if own else 0
        words = self.word(extension) if extension else 0
        at = extension + 2 * z.EXTENSION_UNICODE
        self.unicode = self.word(at) if words >= z.EXTENSION_UNICODE else 0
        table = self.word(z.HEADER_ALPHABET) if own else 0
        self.alphabet = data[table : table + ALPHABET_BYTES] if table else self.format.alphabet
        self.seen = Counter()

    def word(self, at):
        return struct.unpack_from(">H", self.data, at)[0]

    def packed(self, value, header):
        return self.format.address(value, self.word(header))

    def _shift(self, lock, char):
        """The locked alphabet and that of the next Z-character alone, after a shift."""
        if char < z.ZCHAR_SHIFT:
            return lock, (lock + char - z.ZCHAR_SHIFT_V1 + 1) % 3
        if self.format.shift_lock:
            return (lock + char - z.ZCHAR_SHIFT + 1) % 3, None
        return lock, char - z.ZCHAR_SHIFT + 1

    def _code(self, row, char):
        """The ZSCII code of a Z-character that stands for one."""
        if char == z.ZCHAR_SPACE:
            return ord(" ")
        first = char == z.ZCHAR_NEWLINE_V1 and self.format.number == 1
        if first or (row, char) == (2, z.ZCHAR_NEWLINE) and self.format.number > 1:
            return z.ZSCII_NEWLINE
        return self.alphabet[26 * row + char - z.ZCHAR_LETTER]

    def text(self, at, inner=False):
        """The ZSCII codes of the text at an address, and the address after it."""
        out, lock, shift, pending = [], 0, None, ()
        count = self.format.abbreviations // 32
        while True:
            word = self.word(at)
            at += 2
            for char in (word >> 10 & 31, word >> 5 & 31, word & 31):
                row, shift = (lock if shift is None else shift), None
                if pending:
                    kind, value = pending
                    pending = ("low", char << 5) if kind == "high" else ()
                    if kind == "abbreviation":
                        entry = self.word(z.HEADER_ABBREVIATIONS) + 2 * (32 * value + char)
                        out += self.text(2 * self.word(entry), True)[0]
                    elif kind == "low":
                        out.append(value | char)
                elif z.ZCHAR_ABBREVIATION <= char < z.ZCHAR_ABBREVIATION + count:
                    need(not inner, "an abbreviation inside an abbreviation")
                    pending = ("abbreviation", char - z.ZCHAR_ABBREVIATION)
                elif z.ZCHAR_SHIFT_V1 <= char < z.ZCHAR_LETTER:
                    lock, shift = self._shift(lock, char)
                elif (row, char) == (2, z.ZCHAR_ESCAPE):
                    pending = ("high", 0)
                else:
                    out.append(self._code(row, char))
            if word & z.TEXT_END:
                return out, at

    def printable(self, codes):
        """Whether the Standard defines every ZSCII code for output in this version."""
        extra = self.data[self.unicode] if self.unicode else len(z.UNICODE)
        plain = {z.ZSCII_NULL, z.ZSCII_NEWLINE, *range(32, 127)}
        plain |= set(range(z.ZSCII_EXTRA_BASE, z.ZSCII_EXTRA_BASE + extra))
        if self.format.packed_main:
            plain |= {z.ZSCII_TAB, z.ZSCII_SENTENCE_SPACE}
        return plain.issuperset(codes)


def sized(story):
    """The length is in the version's units and the checksum is of the bytes after the header."""
    length = story.word(z.HEADER_LENGTH) * story.format.length_scale
    if story.format.number < 3 or not length:
        return
    need(z.HEADER_BYTES <= length <= len(story.data), "the length does not fit the file")
    need(length <= 1024 * story.format.kilobytes, "the story is too long")
    story.seen["length"] += 1
    total = sum(story.data[z.HEADER_BYTES : length]) & 0xFFFF
    story.seen["checksum"] += total == story.word(z.HEADER_CHECKSUM)


def worded(story):
    """Words ascend by the version's text bytes and none ends before them."""
    at = story.word(z.HEADER_DICTIONARY)
    at += 1 + story.data[at]
    size, count = story.data[at], struct.unpack_from(">h", story.data, at + 1)[0]
    width = story.format.word_bytes
    need(not count or size >= width, "dictionary entries are shorter than their text")
    entries = [story.data[at + 3 + n * size :][:width] for n in range(abs(count))]
    ends = [[entry[n] >> 7 for n in range(0, width, 2)] for entry in entries]
    need(not any(any(end[:-1]) for end in ends), "a word ends before its text does")
    need(count < 0 or entries == sorted(entries), "the dictionary is not in order")
    story.seen.update(words=len(entries), ended=sum(end[-1] for end in ends))
    story.seen["distinct"] += len(set(entries))


def _properties(story, at):
    """The numbers of the properties in the list at an address."""
    form, numbers = story.format, []
    while first := story.data[at]:
        if form.link_bytes == 1:
            size, head = (first >> 5) + 1, 1
        elif first & 0x80:
            size, head = story.data[at + 1] & form.properties or form.property_bytes, 2
        else:
            size, head = (first >> 6) + 1, 1
        need(size <= form.property_bytes, "a property is too long")
        numbers.append(first & form.properties)
        at += head + size
    return numbers


def linked(story):
    """Entries have the version's size, their links are objects and their names fill their size."""
    form, data = story.format, story.data
    first = story.word(z.HEADER_OBJECTS) + form.defaults_bytes
    link = {1: "B", 2: "H"}[form.link_bytes]
    entries, end = [], story.word(z.HEADER_STATIC_MEMORY)
    while first + (len(entries) + 1) * form.entry_bytes <= end:
        at = first + len(entries) * form.entry_bytes + form.attribute_bytes
        entries.append(struct.unpack_from(f">3{link}H", data, at))
        end = min(end, entries[-1][3])
    for number, (parent, sibling, child, table) in enumerate(entries, 1):
        need(max(parent, sibling, child) <= len(entries), f"object {number} has a wild link")
        need(not child or entries[child - 1][0] == number, f"object {number} is not a parent")
        need(not sibling or entries[sibling - 1][0] == parent, f"object {number} has no family")
        name, after = story.text(table + 1) if data[table] else ([], table + 1)
        need(after == table + 1 + 2 * data[table], f"object {number} has a wrong name")
        need(story.printable(name), f"object {number} has a name that cannot print")
        numbers = _properties(story, after)
        story.seen["descending"] += numbers == sorted(set(numbers), reverse=True)
    story.seen["objects"] += len(entries)


def _instruction(story, pc):
    """The encoding at an address, its constant operands by place and what follows them."""
    data, start = story.data, pc
    first, pc = data[pc], pc + 1
    if first == z.OPCODE_EXTENDED and z.opcode(story.format.number, ZKind.EXT, data[pc]):
        kind, number, types, pc = ZKind.EXT, data[pc], None, pc + 1
    elif first < 0x80:
        kind, number = ZKind.TWO, first & 31
        types = [z.OPERAND_VARIABLE if first & bit else z.OPERAND_SMALL for bit in (0x40, 0x20)]
    elif first < 0xB0:
        kind, number, types = ZKind.ONE, first & 15, [first >> 4 & 3]
    elif first < 0xC0:
        kind, number, types = ZKind.ZERO, first & 15, []
    else:
        kind, number, types = (ZKind.VAR if first & 0x20 else ZKind.TWO), first & 31, None
    row = z.opcode(story.format.number, kind, number)
    need(row, f"{start:x}: no opcode {kind.name}:{number}")
    if types is None:
        size = 2 if row.flags & z.OP_WIDE else 1
        bits = int.from_bytes(data[pc : pc + size], "big")
        types = [bits >> shift & 3 for shift in range(8 * size - 2, -2, -2)]
        types, pc = types[: (types + [z.OPERAND_OMITTED]).index(z.OPERAND_OMITTED)], pc + size
    constants = {}
    for place, operand in enumerate(types):
        size = 2 if operand == z.OPERAND_LARGE else 1
        if operand != z.OPERAND_VARIABLE:
            constants[place] = int.from_bytes(data[pc : pc + size], "big")
        pc += size
    return row, constants, pc


def _after(story, row, pc):
    """Where the instruction ends and where its branch goes, past what follows its operands."""
    data, target = story.data, None
    pc += bool(row.flags & z.OP_STORE)
    if row.flags & z.OP_BRANCH:
        offset, pc = data[pc] & 0x3F, pc + 1
        if not data[pc - 1] & 0x40:
            offset, pc = ((offset << 8 | data[pc]) ^ 0x2000) - 0x2000, pc + 1
        target = pc + offset - 2 if offset not in (0, 1) else None
    if row.flags & z.OP_TEXT:
        codes, pc = story.text(pc)
        need(story.printable(codes), f"{pc:x}: text that cannot print")
    return pc, target


def _routine(story, packed):
    """The first instruction of a routine that an operand names."""
    at = story.packed(packed, z.HEADER_ROUTINES_OFFSET)
    need(at < len(story.data) and story.data[at] <= z.ROUTINE_LOCALS, f"{at:x}: not a routine")
    return at + 1 + 2 * story.data[at] * story.format.local_values


def coded(story):
    """Every instruction reached from the first is one the version has."""
    start = story.word(z.HEADER_INITIAL_PC)
    work, done = [_routine(story, start) if story.format.packed_main else start], set()
    calls = ((z.OP_CALL, 0), (z.OP_CALLBACK2, 2), (z.OP_CALLBACK3, 3))
    while work:
        pc = work.pop()
        if pc in done:
            continue
        done.add(pc)
        row, constants, pc = _instruction(story, pc)
        story.seen[row] += 1
        pc, target = _after(story, row, pc)
        called = [constants.get(place) for bit, place in calls if row.flags & bit]
        work += [_routine(story, packed) for packed in called if packed]
        if row.flags & z.OP_PACKED and 0 in constants:
            codes, _ = story.text(story.packed(constants[0], z.HEADER_STRINGS_OFFSET))
            need(story.printable(codes), f"{pc:x}: a string that cannot print")
        if row.flags & z.OP_JUMP and 0 in constants:
            target = pc + ((constants[0] ^ 0x8000) - 0x8000) - 2
        work += [at for at in (target, None if row.flags & z.OP_ENDS else pc) if at is not None]


CHECKS = (sized, worded, linked, coded)


def check(data):
    """What of a story was read, and what was wrong with it."""
    try:
        story = Story(data)
    except (Wrong, struct.error) as error:
        return Counter(), [str(error)]
    wrong = []
    for part in CHECKS:
        try:
            part(story)
        except (Wrong, struct.error, IndexError) as error:
            wrong.append(f"{part.__name__}: {error}")
    return story.seen, wrong


def _stories(path):
    return sorted(path.rglob("*.z[1-8]")) if path.is_dir() else [path]


def main(argv=None):
    """Check each story, and tell which encodings none of them reached."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    paths = [p for path in parser.parse_args(argv).paths for p in _stories(path)]
    seen, failed, begun = {}, 0, time.monotonic()
    for n, path in enumerate(paths, 1):
        data = path.read_bytes()
        found, wrong = check(data)
        seen.setdefault(data[0], Counter()).update(found, stories=1)
        failed += bool(wrong)
        print(*(f"{path}: {line}" for line in wrong), sep="\n", end="\n" * bool(wrong))
        rate = n / (time.monotonic() - begun + 1e-9)
        print(f"\r[{n}/{len(paths)}] {rate:.1f} stories/s", end="", file=sys.stderr)
    print(file=sys.stderr)
    for number, found in sorted(seen.items()):
        rows = z.encodings(number) if 1 <= number <= len(z.VERSIONS) else ()
        missed = sorted({row.name for row in rows if not found[row]})
        facts = {key: count for key, count in found.items() if isinstance(key, str)}
        reached = sum(count for key, count in found.items() if not isinstance(key, str))
        print(f"version {number}: {facts} instructions={reached} unreached={' '.join(missed)}")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
