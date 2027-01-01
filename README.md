# retrochipmap

Hardware maps of retro machines for Python and Rust: which chip answers an address, what its
registers and bits are called, what a read may answer, how banking pages memory, and video
timing. It describes hardware and does not emulate it.

| Machine | CPU | Chips |
|---|---|---|
| `c64` | 6510 | VIC-II, SID, two CIAs, colour RAM, CPU port |
| `cbm1541`, `cbm1571`, `cbm1581` | 6502 | VIAs, CIA, WD1770 or WD1772 |
| `atari2600` | 6507 | TIA, RIOT |
| `atari7800` | 6502 | MARIA, TIA, RIOT |
| `atarist` | 68000 | YM2149, MFP 68901 |
| `spectrum48`, `spectrum128` | Z80 | ULA, AY-3-8912 |
| `vectrex` | 6809 | VIA |

## Python

Python 3.12 or later on Linux, with no dependencies.

```sh
pip install retrochipmap
```

```python
from retrochipmap import c64, machine

c64.SID_BASE, c64.CIA1_ICR, c64.PAL.cycles_per_frame   # constants

m = machine("c64")
m.resolve("memory", 0xD5E4, "write").name              # "SID_V_CTRL", through a mirror
m.banking.region(0xE000, 0x35)                         # "ram"
m.with_banks("SID", [0xD420])                          # a second SID
m.with_labels("ram", "jumps")                          # names BASIC and the KERNAL give memory
```

## Rust

`no_std`, with no dependencies.

```toml
retrochipmap = { git = "https://github.com/anarkiwi/retrochipmap", tag = "v0.1.2" }
```

```rust
use retrochipmap::c64::{self, region, Region};

assert!(c64::SID_WINDOW.contains(0xD5E4));
assert_eq!(region(0x35, 0xE000), Region::Ram);
```

## Docs

- [Machine and chip files](docs/files.md), including boards of your own
- [What reads answer](docs/reads.md)
- [Development and releases](docs/development.md)
