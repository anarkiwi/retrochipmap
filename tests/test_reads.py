"""What registers answer, over the C64's chips and small models."""

import pytest

from retrochipmap import State, machine
from retrochipmap.chips import builtin
from retrochipmap.reads import ALL, Model, Named, ValuePart, counter, derived, latch, submasks

MODEL = machine("c64").spaces["memory"].devices
SID, CIA1, CIA2 = 0xD400, 0xDC00, 0xDD00


def _state(*writes):
    state = State(MODEL)
    for at, (address, value) in enumerate(writes):
        state.write(address, value, 10 * at)
    return state


def test_kinds():
    state = State(MODEL)
    assert state.read(0xD020) == frozenset(range(0xF0, 0x100))
    state.write(0xD060, 0x05, 0)
    assert state.read(0xD020) == state.read(0xD0E0) == {0xF5}
    assert state.read(SID) == ALL and state.read(0xD02F) == {0xFF}
    assert state.read(0xDE00) is None and state.recur(0xDE00) == []
    assert state.recur(0xD012) == [frozenset({v}) for v in range(256)]


def test_reads_that_change_a_chip():
    sensitive = MODEL.sensitive([(0xD000, 0xDE00)])
    chips = {MODEL.canon(a) for a in sensitive}
    assert chips == {0xD01E, 0xD01F, *(c + r for c in (CIA1, CIA2) for r in (8, 11, 13)), CIA2 + 1}
    assert len(MODEL.described([(SID, 0xD800)])) == 0x400


def test_names_only_what_it_describes():
    assert MODEL.names(1) == Named("CPU_PORT", None, 1, fixed=True)
    assert MODEL.names(0xD412)[:5] == ("SID_V_CTRL", 2, 0xD404, 7, "voice")
    assert MODEL.names(0xD060) is None and MODEL.names(0x0314) is None


@pytest.mark.parametrize(
    "control,answers",
    [(0x41, {0, 0xFF}), (0x28, {0}), (0x18, {0}), (0x1C, {0, 0xFF}), (0x81, ALL), (0x21, ALL)],
)
def test_oscillator_by_waveform(control, answers):
    assert State(MODEL).read(SID + 0x1B) == ALL
    assert _state((SID + 0x12, control)).read(SID + 0x1B) == answers


def _released(control, frequency=0xFFFF):
    low, high = (SID + 0x0E, frequency & 0xFF), (SID + 0x0F, frequency >> 8)
    return _state(low, high, (SID + 0x12, 0x08), (SID + 0x12, control))


def test_released_sawtooth():
    """A sawtooth at $FFFF a cycle reads 0 at 0 and 1 cycles, then a new byte each cycle."""
    state = _released(0x20)
    answers = state.read(SID + 0x1B, 33)
    assert {1, 2} <= answers and answers == set(range(132))
    assert state.read(SID + 0x1B) == ALL and state.read(SID + 0x1B, 9000) == ALL
    state.write(SID + 0x0E, 0, 32)
    assert state.read(SID + 0x1B, 33) == ALL
    state.wait()
    assert state.read(SID + 0x1B, 33) == ALL


def test_released_triangle():
    """The triangle falls once the accumulator's top bit is set, and ring modulation may
    invert it at any time."""
    plain = _released(0x10, 0x4000).read(SID + 0x1B, 60)
    ring = _released(0x14, 0x4000).read(SID + 0x1B, 60)
    assert ring == plain | {v ^ 0xFF for v in plain} and plain < ring
    assert _released(0x12).read(SID + 0x1B, 33) == ALL


def test_triangle_turns():
    state = State(Model(MODEL.regs, mirrors=MODEL.mirrors))
    for address, value in ((0x0E, 0x00), (0x0F, 0x80), (0x12, 0x08), (0x12, 0x10)):
        state.write(SID + address, value, 0)
    assert state.read(SID + 0x1B, 256) == {0xFF}
    assert state.read(SID + 0x1B, 257) == {0xFF, 0xFE}


def test_timer_flags():
    state = _state((CIA1 + 0x0E, 0x01))
    assert state.recur(CIA1 + 0x0D) == []
    state.write(CIA1 + 0x0D, 0x7F, 0)
    (flag,) = state.recur(CIA1 + 0x0D)
    assert all(v & 1 for v in flag) and 0x81 in flag
    state.write(CIA1 + 0x0D, 0x81, 0)
    assert state.held(CIA1 + 0x0D) == 1 and state.recur(CIA1 + 0x0D) == []
    state.write(CIA1 + 0x0D, 0x01, 0)
    state.write(CIA1 + 0x0E, 0x09, 0)
    assert state.recur(CIA1 + 0x0D) == []
    unknown = _state((CIA1 + 0x0D, 0x81))
    unknown.write(CIA1 + 0x0D, 0x01, 0)
    assert unknown.held(CIA1 + 0x0D) is None


def test_raster_flag():
    state = _state((0xD011, 0x1B), (0xD012, 0x30), (0xD01A, 0))
    assert len(state.recur(0xD019)) == 1
    state.write(0xD011, 0x9B, 0)
    assert state.recur(0xD019) == [] and 0x70 in state.read(0xD019)


def test_cpu_port():
    assert State(MODEL).read(1) == ALL
    answers = _state((0, 0x2F), (1, 0x35)).read(1)
    assert {v & 0x2F for v in answers} == {0x25} and len(answers) == 8


def test_video_dma_stretches_time():
    assert MODEL.elapsed(1) == (0, 128) and MODEL.elapsed(10) == (8, 146)
    assert machine("cbm1541").spaces["memory"].devices.elapsed(10) == (10, 10)


@pytest.mark.parametrize(
    "name,base", [("vicii", 0), ("sid", 0), ("cia6526", 0), ("mos6510_port", 0)]
)
def test_rules_narrow_their_masks(name, base):
    """A rule answers only what the masks beside it allow."""
    chip = builtin(name)
    regs = {base + offset: read.reg(base) for offset, read in chip.reads.items()}
    state = State(Model(regs))
    for offset, read in chip.reads.items():
        assert all(not v & ~(read.latch | read.ones | read.live) for v in state.read(offset))
        assert all(v & read.ones == read.ones for v in state.read(offset))
        assert regs[offset].ack == read.ack


def test_banks():
    second, third = 0xDE00, SID + 0x20
    model = MODEL.with_banks(SID, 32, (second, third))
    again = MODEL.with_banks(SID, 32, [second]).with_banks(SID, 32, [third])
    assert MODEL.with_banks(SID, 32, ()) is MODEL
    assert again.names(third + 18) == model.names(third + 18)
    assert model.names(second + 11)[:4] == ("SID2_V_CTRL", 1, second + 4, 7)
    assert model.names(third + 0x18).fields[2] == ("SID3_VOLUME", 0x0F)
    assert model.canon(third) == third and model.canon(third + 32) == SID
    state = State(model)
    state.write(second + 18, 0x40, 3)
    state.write(third + 18, 0x28, 4)
    assert state.read(second + 27) == {0, 255} and state.read(third + 27) == {0}
    assert state.read(SID + 27) == ALL


def test_bank_state():
    """A copied chip's rule sees its own writes, times and recurrences, and the rest of the
    machine's."""

    def elapsed(state, at):
        moment = state.since(1, at)
        if moment is None:
            return ALL
        return {state.last(1)[0] + moment[0] + min(state.read(0)) + len(state.recur(2))}

    primary = Model({0: latch(), 1: latch(), 2: counter(live=1), 3: derived(elapsed)})
    state = State(primary.with_banks(1, 3, [4]))
    state.write(0, 7, 0)
    state.write(4, 20, 3)
    assert state.read(6, 5) == {31} and state.read(3, 5) == ALL
    timer = State(MODEL.with_banks(CIA1, 16, [0xDE00]))
    timer.write(0xDE0E, 1, 0)
    timer.write(0xDE0D, 0x7F, 1)
    assert timer.recur(0xDE0D) and not timer.recur(CIA1 + 0x0D)


def test_control_through_a_mirror():
    primary = Model({2: latch(), 3: derived(lambda s, _: {s.held(6) or 0}, 6, 1)}, ((2, 8, 2),))
    model = primary.with_banks(2, 2, [4, 6])
    assert [model.reg(a).ctrl for a in (3, 5, 7)] == [2, 4, 6]


def test_banked_part():
    name = Named("TONE_FIRST", None, 2, part=ValuePart("TONE_LEVEL", 12, 0, 255))
    model = Model({2: latch()}, names={2: name}.get).with_banks(2, 1, [4])
    assert model.names(2) == name and model.names(4).part == ValuePart("TONE2_LEVEL", 12, 0, 255)


@pytest.mark.parametrize(
    "base,size,extras",
    [
        (SID, 0, (0xDE00,)),
        (SID + 32, 32, (0xDE00,)),
        (SID, 32, (0xFFF0,)),
        (SID, 32, (SID + 16,)),
        (SID, 32, (CIA1,)),
        (SID, 32, (0xDE00, 0xDE10)),
    ],
)
def test_refused_banks(base, size, extras):
    with pytest.raises(ValueError):
        MODEL.with_banks(base, size, extras)


def test_relocated_mirror():
    model = machine("cbm1541").spaces["memory"].model
    assert model.canon(0x5C1E) == 0x1C0E and model.names(0x1C0E).name == "VIA2_IER"


def test_submasks():
    for mask in range(256):
        assert submasks(mask) == [v for v in range(256) if v & mask == v]


def test_counter_overlapping_bits():
    state = State(Model({1: counter(mask=3, live=6, ones=1)}))
    assert state.read(1) == {1, 3, 5, 7}
    assert state.recur(1) == [{1, 3}, {3}, {5, 7}, {7}]
    state.write(1, 2, 0)
    assert state.read(1) == {3, 7}
