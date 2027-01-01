"""Chip files: a chip's registers by offset, their bits and what they answer."""

from dataclasses import dataclass, field, replace
from functools import lru_cache
from importlib.resources import files
import tomllib

from .reads import ALL, counter, latch, status, write_only
from .rules import RULES

_ROW = frozenset({"at", "names", "mask"})
_READ = frozenset({"at", "count", "kind", "rule", "latch", "ones", "live", "ack"})
_CHIP = frozenset(
    "size writable registers groups parts fields values reads both read write indexed".split()
)


def only(table, allowed, what):
    """``table``, refusing keys a schema does not have."""
    if unknown := set(table) - set(allowed):
        raise ValueError(f"unknown {what} keys: {sorted(unknown)}")
    return table


def packaged(*path):
    """A packaged TOML file's document."""
    resource = files("retrochipmap").joinpath("data", *path)
    if not resource.is_file():
        raise ValueError(f"no packaged {path[0]} file {path[-1]}")
    return tomllib.loads(resource.read_text("utf-8"))


@dataclass(frozen=True)
class Group:
    """``count`` items of consecutive registers ``names``, ``stride`` apart from ``at``."""

    at: int
    stride: int
    count: int
    selector: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class Read:
    """What a read answers: bits ``latch`` as last written, ``ones`` 1, ``live`` any. ``rule``
    names the function in :mod:`retrochipmap.rules` that narrows it from the chip's state."""

    kind: str
    latch: int = 0
    ones: int = 0
    live: int = 0
    ack: bool = False
    rule: str | None = None

    def reg(self, base):
        """The register model for a chip at ``base``."""
        if self.rule:
            return RULES[self.rule](base)
        if self.kind == "latch":
            return latch(self.latch, self.ones, self.live)
        if self.kind == "counter":
            return counter(self.live, self.latch, self.ones)
        if self.kind == "write_only":
            return write_only(self.live, self.ones)
        return status(lambda _state, _at: ALL, ack=self.ack)


_DEFAULTS = {
    "latch": Read("latch", latch=0xFF),
    "counter": Read("counter", live=0xFF),
    "write_only": Read("write_only", live=0xFF),
    "status": Read("status", live=0xFF),
    "rule": Read("rule", live=0xFF),
}


def read_rows(rows, size):
    """``{offset: Read}`` of a chip file's ``reads``."""
    out = {}
    for row in rows:
        only(row, _READ, "read")
        ruled = row["kind"] == "rule"
        if (
            row["kind"] not in _DEFAULTS
            or ruled != ("rule" in row)
            or ruled > (row.get("rule") in RULES)
        ):
            raise ValueError(f"unknown kind or rule of read: {row}")
        bits = {k: v for k, v in row.items() if k not in ("at", "count")}
        read = Read(**{**_DEFAULTS[row["kind"]].__dict__, **bits})
        masks = (read.latch, read.ones, read.live)
        if any(not 0 <= m <= 0xFF for m in masks) or sum(masks) != masks[0] | masks[1] | masks[2]:
            raise ValueError(f"overlapping or oversize read masks: {row}")
        for offset in range(row["at"], row["at"] + row.get("count", 1)):
            if offset in out or not 0 <= offset < size:
                raise ValueError(f"repeated or out-of-range read at {offset:#x}")
            out[offset] = read
    return out


@dataclass(frozen=True)
class Chip:  # pylint: disable=too-many-instance-attributes
    """A chip's registers by offset, before a machine places and prefixes them.

    ``names`` are the registers read and written alike, outside ``groups``. ``rules`` are
    ``(direction, mask, offset, name)`` for a chip whose reads and writes differ. ``values`` are
    named numbers by the register that takes them.
    """

    size: int
    names: tuple[tuple[int, str], ...] = ()
    groups: tuple[Group, ...] = ()
    rules: tuple[tuple[str, int, int, str], ...] = ()
    parts: dict = field(default_factory=dict)
    fields: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)
    reads: dict = field(default_factory=dict)
    indexed: tuple[str, str, tuple[str, ...]] | None = None
    writable: int | None = None


def _parts(rows):
    """``{register: (value, width, shift, mask)}`` of values split over two registers."""
    out = {}
    for row in rows:
        only(row, {"name", "width", "lo", "hi", "low_bits"}, "part")
        width, low = row["width"], row["low_bits"]
        if not 0 < low <= 8 or not 0 < width - low <= 8:
            raise ValueError(f"a part wider than its registers: {row}")
        for reg, shift, bits in ((row["lo"], 0, low), (row["hi"], low, width - low)):
            if reg in out:
                raise ValueError(f"register {reg} is two parts")
            out[reg] = row["name"], width, shift, (1 << bits) - 1
    return out


def _fields(table):
    """``{register: ((name, mask), ...)}``, each register's masks disjoint."""
    for reg, bits in table.items():
        masks = list(bits.values())
        if any(not 1 <= m <= 0xFF for m in masks) or sum(masks) > 0xFF:
            raise ValueError(f"invalid fields of {reg}")
        if any(a & b for i, a in enumerate(masks) for b in masks[:i]):
            raise ValueError(f"overlapping fields of {reg}")
    return {reg: tuple(bits.items()) for reg, bits in table.items()}


def _values(table):
    """``{register: {name: number}}``, each a byte."""
    if wrong := [n for row in table.values() for n, v in row.items() if not 0 <= v <= 0xFF]:
        raise ValueError(f"values wider than a register: {wrong}")
    return table


def _rules(table, size):
    out = []
    for key, directions in (
        ("both", ("read", "write")),
        ("read", ("read",)),
        ("write", ("write",)),
    ):
        for row in table.get(key, ()):
            only(row, _ROW, "register")
            mask = row.get("mask", size - 1)
            for offset, name in enumerate(row["names"].split(), row["at"]):
                if offset & ~mask or offset >= size:
                    raise ValueError(f"{name} is outside its address lines")
                out += [(direction, mask, offset, name) for direction in directions]
    return tuple(out)


def chip(table):
    """The :class:`Chip` a TOML ``table`` describes."""
    only(table, _CHIP, "chip")
    size = table["size"]
    if size < 1 or size & (size - 1):
        raise ValueError("a chip's size is a power of two")
    names = tuple(
        (offset, name)
        for row in table.get("registers", ())
        for offset, name in enumerate(
            only(row, {"at", "names"}, "register")["names"].split(), row["at"]
        )
    )
    groups = tuple(
        Group(**{"selector": "index", **row, "names": tuple(row["names"].split())})
        for row in table.get("groups", ())
    )
    if any(not g.names or len(g.names) > g.stride for g in groups):
        raise ValueError("invalid register group")
    used = [offset for offset, _ in names] + [
        g.at + k * g.stride + i for g in groups for k in range(g.count) for i in range(len(g.names))
    ]
    if len(set(used)) < len(used) or any(not 0 <= offset < size for offset in used):
        raise ValueError("overlapping or out-of-range register")
    rules = _rules(table, size)
    if rules and used:
        raise ValueError("a chip's registers are shared or by direction, not both")
    out = Chip(
        size,
        names,
        groups,
        rules,
        _parts(table.get("parts", ())),
        _fields(table.get("fields", {})),
        _values(table.get("values", {})),
        read_rows(table.get("reads", ()), size),
        _indexed(table.get("indexed")),
        table.get("writable"),
    )
    selects = set(out.indexed[:2]) if out.indexed else set()
    _known(out, out.parts.keys() | out.fields.keys() | out.values.keys() | selects)
    return out


def _known(target, registers):
    """Refuse ``registers`` that chip ``target`` does not have."""
    known = {n for _, n in target.names} | {r[3] for r in target.rules}
    if unknown := registers - known - {n for g in target.groups for n in g.names}:
        raise ValueError(f"unknown registers: {sorted(unknown)}")


def placed(place, local=()):
    """The chip a machine's ``place`` names, one of its ``local`` chips or packaged, with the
    fields the board's wiring gives its registers."""
    target = local[place["chip"]] if place["chip"] in local else builtin(place["chip"])
    wired = _fields(place.get("fields", {}))
    _known(target, wired.keys())
    return replace(target, fields={**target.fields, **wired}) if wired else target


def _indexed(table):
    if table is None:
        return None
    only(table, {"select", "data", "names"}, "indexed")
    return table["select"], table["data"], tuple(table["names"].split())


@lru_cache(maxsize=None)
def builtin(name):
    """A packaged chip."""
    return chip(packaged("chips", name + ".toml"))


__all__ = ["Chip", "Group", "Read", "builtin", "chip", "placed"]
