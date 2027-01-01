"""The packaged maps against facts stated independently of their files."""

from importlib import import_module
from importlib.resources import files
from types import SimpleNamespace

import pytest

from retrochipmap import ValuePart, cpu, labels, machine
from retrochipmap import atari7800, atarist, c64, cbm1541, cbm1571, cbm1581, chips, kim1


@pytest.mark.parametrize(
    "address,name,index",
    [
        (0xD400, "SID_V_FREQ_LO", 0),
        (0xD412, "SID_V_CTRL", 2),
        (0xD5E4, "SID_V_CTRL", 0),
        (0xD7F8, "SID_MODE_VOL", None),
        (0xD052, "VIC_RASTER", None),
        (0xDCFD, "CIA1_ICR", None),
        (0xDD1E, "CIA2_CRA", None),
        (0x0001, "CPU_PORT", None),
        (0xD03F, None, None),
        (0xDE00, None, None),
    ],
)
def test_c64_registers(address, name, index):
    reg = machine("c64").resolve("memory", address, "write")
    assert (reg and reg.name, reg and reg.index) == (name, index)


def test_c64_volatile_and_windows():
    target = machine("c64")
    assert target.spaces["memory"].volatile == ((0xD000, 0xE000),)
    space, sid = target.chips["SID"]
    assert space == "memory" and sid.contains(0xD7FF) and not sid.contains(0xD800)
    assert sid.canonical(0xD5F8) == c64.SID_MODE_VOL == 0xD418


@pytest.mark.parametrize("bits", range(8))
def test_c64_banking(bits):
    """The PLA's equations for the port's three lines, with no cartridge."""
    loram, hiram, charen = bits & 1, bits & 2, bits & 4
    banking = machine("c64").banking
    upper = "ram" if not (loram or hiram) else "io" if charen else "chargen"
    assert banking.region(0xA000, bits) == ("basic" if loram and hiram else "ram")
    assert banking.region(0xBFFF, bits) == banking.region(0xA000, bits)
    assert banking.region(0xD000, bits) == upper
    assert banking.region(0xFFFF, bits) == ("kernal" if hiram else "ram")
    assert banking.region(0xC000, bits) == banking.region(0x9FFF, bits) == "ram"
    shown = {name for *_, name in banking.ranges(bits)}
    assert shown == {banking.region(a, bits) for a in (0xA000, 0xD000, 0xE000)} - {"ram"}


def test_port_inputs_read_high():
    banking = machine("c64").banking
    assert banking.bits(0x00, 0x00) == 7 and banking.bits(0x00, 0x02) == 5
    assert banking.bits(banking.reset[1], banking.reset[0]) == 7


def test_video():
    assert c64.PAL == machine("c64").video["PAL"]
    assert c64.PAL.cycles_per_frame == 19656 and c64.NTSC.cycles_per_frame == 17095
    assert c64.PAL.geometry == (312, 63)
    assert machine("spectrum48").video["PAL"].cycles_per_frame == 69888
    assert machine("spectrum128").video["PAL"].cycles_per_frame == 70908


def test_extra_sids():
    primary = machine("c64")
    multi = primary.with_banks("SID", [0xD420, 0xDE00])
    memory = multi.spaces["memory"]
    assert memory.volatile == ((0xD000, 0xE000),)
    assert primary.resolve("memory", 0xD427, "write").name == "SID_V_FREQ_LO"
    for base, prefix in ((0xD400, "SID"), (0xD420, "SID2"), (0xDE00, "SID3")):
        reg = multi.resolve("memory", base + 17, "write")
        assert (reg.name, reg.index, reg.addr) == (f"{prefix}_V_PW_HI", 2, base + 17)
        assert reg.part == ValuePart(f"{prefix}_V_PW", 12, 8, 0x0F)
        packed = multi.resolve("memory", base + 23, "write")
        assert dict(packed.fields) == {
            f"{prefix}_RESONANCE": 0xF0,
            f"{prefix}_FILTER_ROUTING": 0x0F,
        }
        assert memory.devices.reg(base + 27).ctrl == base + 18
    assert multi.resolve("memory", 0xD440, "read").addr == 0xD400
    assert primary.with_banks("SID", []) is primary
    with pytest.raises(ValueError, match="overlap"):
        primary.with_banks("SID", [0xDC00])


def test_labels():
    plain = machine("c64")
    assert plain.resolve("memory", 0x2B, "read") is None
    named = plain.with_labels("ram", "vectors", "jumps", "kernal", "basic")
    for address, name in (
        (0x2B, "TXTTAB"),
        (0x2C, "TXTTAB_HI"),
        (0x0314, "CINV"),
        (0x0400, "SCREEN_RAM"),
        (0xFFFF, "CPU_IRQ_VECTOR_HI"),
        (0xFFD2, "CHROUT"),
        (0xEA31, "KEY"),
        (0xD418, "SID_MODE_VOL"),
    ):
        assert named.resolve("memory", address, "read").name == name
    assert labels("c64", "ram")["RNDX"] == (0x8B, 5)
    with pytest.raises(ValueError, match="no labels"):
        plain.with_labels("dos")
    with pytest.raises(ValueError, match="overlap"):
        machine("cbm1541").with_labels("ram").with_labels("ram")


@pytest.mark.parametrize(
    "model,address,name",
    [
        ("cbm1541", 0x1C0E, "VIA2_IER"),
        ("cbm1541", 0x7BFC, "VIA1_PCR"),
        ("cbm1541", 0x9800, None),
        ("cbm1571", 0x3FFF, "WD_DATA"),
        ("cbm1571", 0x400D, "CIA_ICR"),
        ("cbm1571", 0x4010, "CIA_PRA"),
        ("cbm1571", 0x7FFF, "CIA_CRB"),
        ("cbm1581", 0x5FFD, "CIA_ICR"),
        ("cbm1581", 0x7FFF, "WD_DATA"),
    ],
)
def test_drives(model, address, name):
    reg = machine(model).resolve("memory", address, "read")
    assert (reg and reg.name) == name


def test_atari_decoding():
    vcs, prosystem = machine("atari2600"), machine("atari7800")
    assert vcs.resolve("memory", 0x0002, "write").name == "WSYNC"
    assert vcs.resolve("memory", 0x0002, "read").name == "CXP0FB"
    assert vcs.resolve("memory", 0x0032, "read").name == "CXP0FB"
    assert vcs.resolve("memory", 0x0296, "write").name == "TIM64T"
    assert vcs.resolve("memory", 0x0284, "write").name == "PA7"
    assert vcs.resolve("memory", 0x1284, "read") is None
    assert prosystem.resolve("memory", 0x0324, "write").name == "WSYNC"
    assert prosystem.resolve("memory", 0x0002, "write") is None
    assert prosystem.resolve("memory", 0x0001, "write").name == "INPTCTRL"
    assert prosystem.spaces["memory"].region(0x1801) == ("RAM", 1)
    assert prosystem.spaces["memory"].region(0xFFFF) is None
    assert (atari7800.AUDC0, atari7800.CTRL, atari7800.SWCHB) == (0x15, 0x3C, 0x282)


def test_spectrum_ports():
    target = machine("spectrum128")
    assert target.resolve("port", 0x7FFD, "write").name == "MEMORY_BANK"
    assert target.resolve("port", 0xFFFD, "write").name == "AY_SELECT"
    assert target.resolve("port", 0xFFFD, "read").name == "AY_DATA"
    assert target.resolve("port", 0xBFFD, "write").name == "AY_DATA"
    assert target.resolve("port", 0x12FE, "read").name == "ULA_KEYBOARD_EAR"
    assert target.resolve("memory", 0xFFFD, "read") is None
    for bad in (("port", 65536, "read"), ("port", 0, "fetch")):
        with pytest.raises(ValueError):
            target.resolve(*bad)


def test_vectrex():
    target = machine("vectrex")
    memory = target.spaces["memory"]
    assert target.cpu.byte_order == "big" and target.cpu.vectors["RESET"] == 0xFFFE
    assert memory.resolve(0xD00D, "read").name == "VIA_IFR"
    assert memory.resolve(0xD7F1, "write").name == "VIA_PA"
    assert memory.resolve(0xD800, "read") is None
    assert memory.volatile == ((0xD000, 0xE000),) and memory.region(0xC880) == ("RAM", 0x80)


@pytest.mark.parametrize(
    "address,read,write",
    [
        (0xFF8800, "YM_DATA", "YM_SELECT"),
        (0xFF8802, None, "YM_DATA"),
        (0xFF88FE, None, "YM_DATA"),
        (0xFF8801, None, None),
        (0xFF8900, None, None),
        (0xFFFA01, "MFP_GPDR", "MFP_GPDR"),
        (0xFFFA07, "MFP_IERA", "MFP_IERA"),
        (0xFFFA19, "MFP_TACR", "MFP_TACR"),
        (0xFFFA25, "MFP_TDDR", "MFP_TDDR"),
        (0xFFFA2F, "MFP_UDR", "MFP_UDR"),
        (0xFFFA06, None, None),
        (0xFFFA31, None, None),
        (0x008800, None, None),
    ],
)
def test_atarist_registers(address, read, write):
    target = machine("atarist")
    found = [target.resolve("memory", address, d) for d in ("read", "write")]
    assert [reg and reg.name for reg in found] == [read, write]


def test_atarist():
    target = machine("atarist")
    memory = target.spaces["memory"]
    assert memory.volatile == ((0xFF8000, 0x1000000),)
    assert memory.region(0x3FFFFF) == ("RAM", 0x3FFFFF) and memory.region(0x400000) is None
    assert target.video["PAL"].cycles_per_frame == 160256
    assert labels(target, "vectors")["CPU_IRQ4_VECTOR"] == (0x70, 4)
    assert atarist.CPU_IRQ4_VECTOR == 0x70
    with pytest.raises(ValueError):
        target.resolve("memory", 0x1000000, "read")


def test_indexed_registers_by_inverted_line():
    write, events = SimpleNamespace(direction="write", role="data"), []
    observe = machine("atarist").observe(events.append)
    for address, value in ((0xFF8800, 7), (0xFF8801, 0), (0xFF8802, 0x38), (0xFF8803, 0)):
        observe(None, write, address, value)
    assert [(e.name, e.value) for e in events] == [("YM_SELECT", 7), ("YM_MIXER", 0x38)]


def test_cpus():
    assert cpu("6809").byte_order == "big" and cpu("6809").vectors["FIRQ"] == 0xFFF6
    assert cpu("6510").vectors["IRQ"] == c64.CPU_IRQ_VECTOR == 0xFFFE
    assert cpu("z80").entries == {"RESET": 0, "INT": 0x38, "NMI": 0x66}
    assert (cpu("6507").top, cpu("68000").top) == (0x10000, 0x1000000)
    with pytest.raises(ValueError):
        cpu("none")


def test_constants():
    assert (c64.SID_BASE, c64.SID_SIZE, c64.SID_END, c64.SID_WRITABLE) == (0xD400, 32, 0xD800, 25)
    assert (c64.CIA1_TALO, c64.CIA2_ICR, c64.VIC_IRQMSK) == (0xDC04, 0xDD0D, 0xD01A)
    assert (c64.SID_VOICE_STRIDE, c64.SID_VOICE_COUNT) == (7, 3)
    assert (cbm1581.CIA_END, cbm1581.WD_BASE) == (0x6000, 0x6000)


@pytest.mark.parametrize(
    "name", sorted(path.stem for path in files("retrochipmap").glob("data/machines/*.toml"))
)
def test_constants_resolve_to_their_names(name):
    """Every register a machine resolves is a constant at an address that resolves to it."""
    target, module = machine(name), import_module(f"retrochipmap.{name}")
    found = set()
    for space, spec in target.spaces.items():
        for direction in ("read", "write"):
            for address in range(target.cpu.top - 0x10000, target.cpu.top):
                if reg := spec.resolve(address, direction):
                    found.add((space, direction, reg.name))
    assert found
    for space, direction, label in found:
        suffixed = f"{label}_{direction.upper()}"
        address = getattr(module, suffixed if hasattr(module, suffixed) else label)
        assert target.resolve(space, address, direction).name == label


@pytest.mark.parametrize(
    "address,read,write",
    [
        (0x1700, "USER_PAD", "USER_PAD"),
        (0x1708, "USER_PAD", "USER_PAD"),
        (0x1706, "USER_CLKRDT", "USER_CLK64T"),
        (0x1747, "SYSTEM_CLKRDI", "SYSTEM_CLKKT"),
        (0x170E, "USER_CLKRDTI", "USER_CLK64TI"),
        (0x1773, "SYSTEM_PBDD", "SYSTEM_PBDD"),
        (0x1780, None, None),
    ],
)
def test_kim1_registers(address, read, write):
    for direction, name in (("read", read), ("write", write)):
        reg = machine("kim1").resolve("memory", address, direction)
        assert (reg and reg.name) == name


def test_kim1():
    target = machine("kim1")
    regions = [target.spaces["memory"].region(a) for a in (0x3FF, 0x400, 0x17FF, 0x1C4F)]
    assert regions == [("RAM", 0x3FF), None, ("RRIOT_RAM", 0x7F), ("MONITOR", 0x44F)]
    ram, monitor = labels("kim1", "ram"), labels("kim1", "monitor")
    assert ram["MODE"] == (0xFF, 1) and ram["NMIV"] == (0x17FA, 2) and ram["ID"] == (0x17F9, 1)
    assert monitor["OUTCH"] == (0x1EA0, 1) and kim1.CPU_HZ == target.clocks["CPU_HZ"] == 10**6


def test_board_wiring_and_chip_bits():
    assert cbm1541.VIA1_PB_DATA_OUT == 2 and not hasattr(cbm1541, "VIA1_PA_FSDIR")
    assert cbm1571.VIA1_PA_2MHZ == cbm1581.CIA_PRB_FSDIR == 0x20
    assert cbm1581.CIA_ICR_SP == c64.CIA1_ICR_SP == 8 and not hasattr(c64, "CIA1_PRB_FSDIR")
    assert cbm1581.WD_CMD_READ_SECTOR | cbm1581.WD_CMD_NO_SPINUP == 0x88
    assert atari7800.CTRL_DMA_ON | atari7800.CTRL_WIDE_CHARACTERS == 0x50
    fields = dict(machine("cbm1571").resolve("memory", 0x1801, "write").fields)
    assert fields["VIA1_PA_SIDE"] == 4


def test_names_of_registers_a_chip_lacks_are_refused():
    with pytest.raises(ValueError, match="unknown registers"):
        chips.placed({"chip": "via6522", "fields": {"PC": {"BIT": 1}}})
    with pytest.raises(ValueError, match="wider"):
        chips.chip({"size": 1, "registers": [{"at": 0, "names": "A"}], "values": {"A": {"B": 256}}})
