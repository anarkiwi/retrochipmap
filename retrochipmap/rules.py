"""Reads computed from a chip's state, by the names chip files use. Each takes the chip's base."""

from .reads import ALL, derived, status, submasks

#: Fewest raster lines of a frame (NTSC 6567R56A): a compare line below it recurs.
LINES = 262

_SYNC, _RING, _TEST = 0x02, 0x04, 0x08
_TRI, _SAW, _PULSE = 0x10, 0x20, 0x40
_ICR = frozenset(f | b for f in range(32) for b in (0, 0x80))
_IRQ = frozenset(0x70 | f | b for f in range(16) for b in (0, 0x80))


def _ramp(wave, ring, freq, cycles):
    """A sawtooth or triangle's bytes ``cycles`` after its accumulator left zero."""
    out = set()
    for elapsed in cycles:
        acc = freq * elapsed & 0xFFFFFF
        if wave == _SAW:
            out.add(acc >> 16)
            continue
        level, msb = acc >> 15 & 0xFF, acc >> 23
        out.add(level ^ 0xFF if msb else level)
        if ring:
            out.add(level if msb else level ^ 0xFF)
    return out


def _released(state, at, freq3, ctrl3):
    """``(frequency, cycles)`` of voice 3 since its test bit fell, or None where unknown. The
    8580 counts a cycle later than the 6581."""
    _, prev, when = state.last(ctrl3)
    since = state.since(ctrl3, at)
    lo, hi = state.last(freq3), state.last(freq3 + 1)
    if prev is None or not prev & _TEST or since is None or None in (lo, hi):
        return None
    if any(w[2] is not None and w[2] > when for w in (lo, hi)) or since[1] - since[0] > 4096:
        return None
    return hi[0] << 8 | lo[0], range(max(since[0] - 1, 0), since[1] + 1)


def sid_osc3(base):
    """Voice 3's waveform output, from its control register."""
    freq3, ctrl3 = base + 0x0E, base + 0x12

    def values(state, at):
        ctrl = state.held(ctrl3)
        if ctrl is None:
            return ALL
        wave = ctrl & 0xF0
        if wave == _PULSE:
            return {0, 0xFF}
        if wave not in (_SAW, _TRI):
            return ALL
        if ctrl & _TEST:
            return {0, 0xFF} if wave == _TRI and ctrl & _RING else {0}
        run = None if ctrl & _SYNC else _released(state, at, freq3, ctrl3)
        return ALL if run is None else _ramp(wave, ctrl & _RING, *run)

    return derived(values, ctrl3, 0xFE)


def _icr_mask(prev, value):
    """The interrupt mask a write to the ICR leaves: bit 7 sets the bits given, else clears."""
    if value & 0x80:
        return None if prev is None else prev | value & 0x1F
    if value & 0x1F == 0x1F:
        return 0
    return None if prev is None else prev & ~value & 0x1F


def cia_icr(base):
    """Interrupt flags, cleared by the read. A timer running continuously on the clock with its
    interrupt masked off sets its flag in some later read."""

    def recur(state, _addr):
        mask = state.held(base + 0x0D)
        out = []
        for flag, ctrl, bits in ((1, 0x0E, 0x29), (2, 0x0F, 0x69)):
            held = state.held(base + ctrl)
            if held is not None and held & bits == 1 and mask is not None and not mask & flag:
                out.append(frozenset(v for v in _ICR if v & flag))
        return out

    return status(lambda _state, _at: _ICR, recur, ack=True, fold=_icr_mask)


def vic_irq(base):
    """Interrupt flags. The raster flag recurs where every frame reaches the compare line and
    its interrupt is off."""

    def recur(state, _addr):
        ctl, line, enabled = (state.held(base + r) for r in (0x11, 0x12, 0x1A))
        if None in (ctl, line, enabled) or enabled & 1 or (ctl & 0x80) << 1 | line >= LINES:
            return []
        return [frozenset(v for v in _IRQ if v & 1)]

    return status(lambda _state, _at: _IRQ, recur)


def mos6510_port(base):
    """The port's output bits as written, its inputs any."""

    def values(state, _at):
        direction, data = state.held(base), state.held(base + 1)
        if direction is None or data is None:
            return ALL
        return {data & direction & 0x3F | x for x in submasks(~direction & 0x3F | 0xC0)}

    return derived(values)


RULES = {rule.__name__: rule for rule in (sid_osc3, cia_icr, vic_irq, mos6510_port)}
