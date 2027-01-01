"""Machine files: a CPU, and chips placed on its address lines."""

from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache
from pathlib import Path
import tomllib
from typing import NamedTuple

from . import chips
from .chips import only, packaged
from .reads import Model, Named, ValuePart
from .timing import Video

_MACHINE = frozenset("source cpu volatile regions elapsed chips chip banking video clocks".split())
_PLACE = frozenset(
    "chip name prefix select space only reads fields fixed volatile lines inverted".split()
)
_SPACES = ("memory", "port")


class Event(NamedTuple):
    """A named byte access at its original bus address."""

    space: str
    address: int
    direction: str
    value: int
    name: str
    index: int | None


@dataclass(frozen=True)
class Cpu:
    """A CPU's buses. ``vectors`` are where its handlers' pointers of ``vector_bytes`` are,
    ``entries`` addresses it starts executing at."""

    name: str
    address_bits: int
    byte_order: str
    vectors: dict = field(default_factory=dict)
    entries: dict = field(default_factory=dict)
    vector_bytes: int = 2

    @property
    def top(self):
        """The end of the addresses a program forms, of which a 6507 drives only some lines."""
        return 1 << max(self.address_bits, 16)


class Window(NamedTuple):
    """A chip answers ``address & mask == base``, its ``size`` registers repeating there."""

    mask: int
    base: int
    size: int
    top: int = 0x10000

    def contains(self, address):
        """Whether the chip answers ``address``."""
        return address & self.mask == self.base

    def canonical(self, address):
        """The unmirrored address of the register at ``address``."""
        return self.base + (address & (self.size - 1))

    @property
    def end(self):
        """The end of the consecutive addresses answered from ``base``."""
        return self.base + (self.mask & -self.mask)

    @property
    def spans(self):
        """Every ``(start, end)`` the chip answers."""
        return _matches(self.mask, self.base, self.top)


def _matches(mask, match, top):
    """Ascending ``(start, end)`` of addresses below ``top`` with ``address & mask == match``."""
    block = mask & -mask
    out, free = [match], ~mask & (top - block)
    while free:
        bit = free & -free
        out += [a | bit for a in out]
        free ^= bit
    return tuple((base, base + block) for base in out)


def spans(ranges):
    """Sorted half-open ``ranges``, touching ones joined."""
    out = []
    for lo, hi in sorted(ranges):
        if out and lo <= out[-1][1]:
            out[-1] = out[-1][0], max(out[-1][1], hi)
        else:
            out.append((lo, hi))
    return tuple(out)


@dataclass(frozen=True)
class Banking:
    """A CPU port paging regions. ``windows`` are ``(start, end, regions)`` by the port's bits
    ``mask``, its two bytes ``direction`` and ``data`` holding ``reset`` at power-on."""

    direction: int
    data: int
    mask: int
    reset: tuple[int, int]
    windows: tuple[tuple[int, int, tuple[str, ...]], ...]

    def bits(self, data, direction=0xFF):
        """The bank the two port bytes select, an input bit pulled high."""
        return (data | ~direction) & self.mask

    def region(self, address, data, direction=0xFF):
        """The region a CPU read of ``address`` reaches, ``"ram"`` outside the windows."""
        bank = self.bits(data, direction)
        return next((r[bank] for lo, hi, r in self.windows if lo <= address < hi), "ram")

    def ranges(self, data, direction=0xFF):
        """``(start, end, region)`` of each window not showing RAM."""
        bank = self.bits(data, direction)
        return [(lo, hi, r[bank]) for lo, hi, r in self.windows if r[bank] != "ram"]


@dataclass(frozen=True)
class Space:
    """An address space's registers. ``model`` names them; ``devices`` also says what a read
    answers, and names no address it does not describe."""

    model: Model
    devices: Model
    ranges: tuple
    regions: tuple
    banks: dict
    rules: dict
    latches: tuple = ()

    @cached_property
    def volatile(self):
        """Half-open device ranges, including partially decoded registers and extra banks."""
        banks = [(base, base + size) for _, size, base in self.model.extra_banks]
        rules = {rule[:2] for rules in self.rules.values() for rule in rules}
        decoded = [span for rule in rules for span in _matches(*rule, self.model.top)]
        return spans((*self.ranges, *banks, *decoded))

    def region(self, address):
        """The enclosing region and byte offset, if described."""
        return next(
            ((name, address - lo) for lo, hi, name in self.regions if lo <= address < hi), None
        )

    def resolve(self, address, direction):
        """The register an access reaches, or None."""
        if reg := self.model.names(self.model.canon(address)):
            return reg
        return next(
            (r for mask, match, r in self.rules[direction] if address & mask == match), None
        )


@dataclass(frozen=True)
class Machine:  # pylint: disable=too-many-instance-attributes
    """A machine's address spaces, banking and timing. ``chips`` places each chip by name as
    ``(space, window)``; ``video`` has each standard's :class:`~.timing.Video` and ``clocks``
    other rates in Hz."""

    name: str
    source: str
    cpu: Cpu
    spaces: dict[str, Space]
    chips: dict[str, tuple[str, Window]]
    banking: Banking | None = None
    video: dict[str, Video] = field(default_factory=dict)
    clocks: dict[str, int] = field(default_factory=dict)

    def with_banks(self, name, extras, *, space="memory"):
        """Add copies of chip ``name`` at the base addresses ``extras``, numbered from 2."""
        spec = self.spaces[space]
        primary, size = spec.banks[name]
        extras = tuple(extras)
        if not extras:
            return self
        if any(spec.model.names(a) for base in extras for a in range(base, base + size)):
            raise ValueError("device bank overlaps a register")
        spec = replace(
            spec,
            model=spec.model.with_banks(primary, size, extras),
            devices=spec.devices.with_banks(primary, size, extras),
        )
        return replace(self, spaces={**self.spaces, space: spec})

    def with_labels(self, *sets):
        """Also name the memory cells of the label ``sets`` (:func:`labels`)."""
        spec, names = self.spaces["memory"], {}
        for cells in sets:
            for name, (address, size) in labels(self, cells).items():
                names[address] = Named(name, None, address)
                if size == 2:
                    names[address + 1] = Named(name + "_HI", None, address + 1)
        if clash := [a for a in names if spec.model.names(a)]:
            raise ValueError(f"labels overlap registers: {[hex(a) for a in clash]}")
        known = spec.model.names
        model = replace(spec.model, names=lambda a: names.get(a) or known(a))
        return replace(self, spaces={**self.spaces, "memory": replace(spec, model=model)})

    def resolve(self, space, address, direction):
        """Look up a register without changing the physical address the CPU used."""
        if direction not in ("read", "write") or not 0 <= address < self.cpu.top:
            raise ValueError("invalid bus access")
        if spec := self.spaces.get(space):
            return spec.resolve(address, direction)
        return None

    def observe(self, record):
        """An observer of a run's accesses, calling ``record`` with each register's
        :class:`Event`.

        An access through an indexed register takes the name its last selection gives it. The
        selection lasts as long as the observer, so one observer can follow several calls.
        """
        selects, windows, selected = {}, {}, {}
        for space, spec in self.spaces.items():
            for select, data, names in spec.latches:
                selects[space, select] = space, data
                windows[space, data] = names

        def visit(_site, access, address, value):
            if access is None or access.direction == "fetch":
                return
            space = "port" if access.role == "port" else "memory"
            if reg := self.resolve(space, address, access.direction):
                key = space, reg.name
                name, latch = reg.name, selected.get(key)
                if latch is not None and latch < len(windows[key]):
                    name = windows[key][latch]
                elif key in selects and access.direction == "write":
                    selected[selects[key]] = value
                record(Event(space, address, access.direction, value, name, reg.index))

        return visit


def _registers(chip, place, window):
    """Each uniform register of a placed chip as :class:`Named`."""
    prefix, fixed = place["prefix"], place.get("fixed", False)

    def add(name, index, base, stride=0, selector="index"):
        part = chip.parts.get(name)
        return Named(
            prefix + name,
            index,
            base,
            stride,
            selector,
            part and ValuePart(prefix + part[0], *part[1:]),
            tuple((prefix + n, m) for n, m in chip.fields.get(name, ())),
            fixed,
        )

    for offset, name in chip.names:
        yield add(name, None, window.base + offset)
    for group in chip.groups:
        for offset, name in enumerate(group.names, window.base + group.at):
            for k in range(group.count):
                yield add(name, k, offset, group.stride, group.selector)


def _rules(chip, place, window):
    """``(direction, mask, match, register)`` of a placed chip whose reads and writes differ."""
    lines = place.get("lines", range(window.top.bit_length() - 1))
    inverted = sum(1 << line for line in place.get("inverted", ()))

    def spread(bits):
        return sum(1 << line for i, line in enumerate(lines) if bits >> i & 1)

    wanted = place["only"].split() if "only" in place else None
    if wanted and (unknown := set(wanted) - {rule[3] for rule in chip.rules}):
        raise ValueError(f"unknown registers: {sorted(unknown)}")
    for direction, mask, offset, name in chip.rules:
        if wanted is None or name in wanted:
            decoded = spread(mask)
            match = window.base | spread(offset) ^ inverted & decoded
            named = Named(place["prefix"] + name, None, match)
            yield direction, window.mask | decoded, match, named


class _Builder:  # pylint: disable=too-many-instance-attributes
    """Collects one address space's chips."""

    def __init__(self, top):
        self.top = top
        self.names, self.regs, self.banks = {}, {}, {}
        self.rules = {"read": [], "write": []}
        self.mirrors, self.ranges, self.latches, self.windows = [], [], [], []

    def place(self, chip, place, window):
        """Add a chip's registers at ``window``."""
        if chip.rules:
            for direction, mask, match, reg in _rules(chip, place, window):
                if any(not (match ^ v) & mask & m for m, v, _ in self.rules[direction]):
                    raise ValueError(f"ambiguous address decode of {reg.name}")
                self.rules[direction].append((mask, match, reg))
            if chip.indexed:
                select, data, names = chip.indexed
                prefix = place["prefix"]
                row = prefix + select, prefix + data, tuple(prefix + n for n in names)
                self.latches.append(row)
            return
        if not place.keys().isdisjoint(("only", "lines", "inverted")):
            raise ValueError("only, lines and inverted need a chip with read and write registers")
        if any(a < hi and lo < b for a, b in window.spans for lo, hi in self.windows):
            raise ValueError(f"{place['name']} overlaps another chip")
        self.windows += window.spans
        for lo, hi in window.spans:
            if lo != window.base:
                self.mirrors.append((lo, hi, window.size, window.base))
            elif hi - lo > window.size:
                self.mirrors.append((lo, hi, window.size))
        if place.get("volatile", True):
            self.ranges += window.spans
        self.names.update((reg.addr, reg) for reg in _registers(chip, place, window))
        reads = {**chip.reads, **chips.read_rows(place.get("reads", ()), chip.size)}
        for offset, read in reads.items():
            self.regs[window.base + offset] = read.reg(window.base)
        self.banks[place["name"]] = window.base, window.size

    def space(self, regions, volatile, elapsed):
        """The finished :class:`Space`."""
        mirrors, names, regs = tuple(self.mirrors), self.names, self.regs
        common = {"mirrors": mirrors, "top": self.top}
        if elapsed:
            common["elapsed"] = elapsed
        described = {a: reg for a, reg in names.items() if a in regs}
        return Space(
            Model({}, names=names.get, **common),
            Model(regs, names=described.get, **common),
            spans((*self.ranges, *volatile)),
            regions,
            self.banks,
            self.rules,
            tuple(self.latches),
        )


def _window(place, chip, top):
    mask, base = place["select"]
    window = Window(mask, base, chip.size, top)
    block = mask & -mask
    if not 0 < mask < top or base & ~mask or (not chip.rules and block < chip.size):
        raise ValueError(f"invalid select of {place['name']}")
    return window


def _regions(rows, top):
    end = 0
    for lo, hi, _ in sorted(rows):
        if not end <= lo < hi <= top:
            raise ValueError("overlapping or empty regions")
        end = hi
    return tuple(tuple(row) for row in rows)


def _elapsed(row):
    only(row, {"slip", "scale", "extra"}, "elapsed")
    slip, scale, extra = row["slip"], row["scale"], row["extra"]
    return lambda n: (max(n - slip, 0), scale * n + extra)


def _banking(row, top):
    only(row, {"direction", "data", "mask", "reset", "windows"}, "banking")
    if row["mask"] & (row["mask"] + 1):
        raise ValueError("the bank port's bits are its lowest")
    windows = tuple((*w["at"], tuple(w["regions"])) for w in row["windows"])
    _regions(windows, top)
    if any(len(regions) != row["mask"] + 1 for *_, regions in windows):
        raise ValueError("a bank window has one region for each bank")
    return Banking(row["direction"], row["data"], row["mask"], tuple(row["reset"]), windows)


@lru_cache(maxsize=None)
def cpu(name):
    """A packaged CPU."""
    table = packaged("cpus.toml")
    if name not in table:
        raise ValueError(f"unknown CPU {name}")
    return Cpu(name, **table[name])


def parse(name, table):
    """The :class:`Machine` a TOML ``table`` describes."""
    only(table, _MACHINE, "machine")
    local = {key: chips.chip(value) for key, value in table.get("chip", {}).items()}
    processor = cpu(table["cpu"])
    spaces, placed = {}, {}
    for place in table.get("chips", ()):
        only(place, _PLACE, "placement")
        place = {"prefix": place["name"] + "_", "space": "memory", **place}
        if place["space"] not in _SPACES or place["name"] in placed:
            raise ValueError(f"invalid space or repeated name of {place['name']}")
        chip = chips.placed(place, local)
        window = _window(place, chip, processor.top)
        spaces.setdefault(place["space"], _Builder(processor.top)).place(chip, place, window)
        placed[place["name"]] = place["space"], window
    memory = spaces.setdefault("memory", _Builder(processor.top))
    regions = _regions(table.get("regions", ()), processor.top)
    volatile = [tuple(row) for row in table.get("volatile", ())]
    elapsed = _elapsed(table["elapsed"]) if "elapsed" in table else None
    return Machine(
        name,
        table["source"],
        processor,
        {
            key: b.space(regions, volatile, elapsed) if b is memory else b.space((), (), None)
            for key, b in spaces.items()
        },
        placed,
        _banking(table["banking"], processor.top) if "banking" in table else None,
        {key: Video(**row) for key, row in table.get("video", {}).items()},
        dict(table.get("clocks", {})),
    )


def load(path):
    """Load a machine from a TOML file, its chips the file's own or packaged."""
    path = Path(path)
    return parse(path.stem, tomllib.loads(path.read_text("utf-8")))


@lru_cache(maxsize=None)
def machine(name):
    """A packaged machine."""
    return parse(name, packaged("machines", name + ".toml"))


@lru_cache(maxsize=None)
def _packaged_labels(name):
    out = {}
    for key, table in packaged("labels", name + ".toml").items():
        only(table, {"cells", "addresses"}, "label")
        cells = {label: (address, 1) for label, address in table.get("addresses", {}).items()}
        for row in table.get("cells", ()):
            address = row["at"]
            for cell in row["names"].split():
                label, _, size = cell.partition(":")
                cells[label] = address, int(size or 1)
                address += cells[label][1]
        out[key] = cells
    return out


def labels(target, cells):
    """``{name: (address, bytes)}`` of a machine's label set ``cells``: ``"vectors"``, the CPU's,
    or one its firmware defines, such as the C64's ``"ram"``, ``"jumps"``, ``"kernal"`` and
    ``"basic"``."""
    target = machine(target) if isinstance(target, str) else target
    if cells == "vectors":
        size = target.cpu.vector_bytes
        return {f"CPU_{n}_VECTOR": (at, size) for n, at in target.cpu.vectors.items()}
    packs = _packaged_labels(target.name)
    if cells not in packs:
        raise ValueError(f"{target.name} has no labels {cells}")
    return dict(packs[cells])
