# Machine and chip files

The maps are TOML files in [`retrochipmap/data`](../retrochipmap/data). `machine(name)` reads a
packaged machine and `load(path)` one of your own. Both refuse unknown keys, overlapping chips
and ambiguous decoding. Ranges include their start and exclude their end.

```toml
source = "the schematic"
cpu = "6809"
chips = [{ chip = "sid", name = "SID", select = [0xFFE0, 0x1040] }]
```

## Machines

| Key | Value |
|---|---|
| `source` | Where the map comes from |
| `cpu` | A CPU in `cpus.toml` |
| `chips` | Placed chips, below |
| `chip.NAME` | A chip only this machine has, used before a packaged one of that name |
| `regions` | `[start, end, name]` rows for `space.region(address)` |
| `volatile` | `[start, end]` rows of device addresses that no placed chip answers |
| `banking` | The CPU port: its `direction` and `data` addresses, `mask`, `reset` bytes, and `windows` with one region for each bank |
| `video.NAME` | `clock_hz`, `lines`, `cycles_per_line` and optionally `kernal_latch` |
| `clocks` | Other rates in Hz, such as `CPU_HZ` |
| `elapsed` | `slip`, `scale`, `extra`: `n` CPU cycles between two accesses take from `n - slip` to `scale * n + extra` cycles |

A placed chip answers an address where `address & mask == base`, and its registers repeat over
the whole window.

| Key | Value |
|---|---|
| `chip`, `name` | The chip file, and this chip's name on the machine |
| `select` | `[mask, base]` |
| `prefix` | Before each register's name, `NAME_` unless given |
| `space` | `"memory"` unless `"port"` |
| `only` | The registers that are decoded, of a chip with `read` and `write` rows |
| `lines` | The address line each of the chip's own lines is on, where they are not the lowest |
| `inverted` | The address lines that reach the chip inverted |
| `reads` | Rows that replace the chip's |
| `fields` | Masks of bits the board's wiring names, by register, as a chip's |
| `fixed` | The registers keep their identity in storage, such as a CPU port |
| `volatile` | `false` where accesses are not device accesses |

## Chips

| Key | Value |
|---|---|
| `size` | Registers, a power of two |
| `registers` | `{ at, names }` rows of consecutive registers, read and written alike |
| `groups` | `{ at, stride, count, selector, names }` rows of repeated registers |
| `read`, `write`, `both` | `{ at, mask, names }` rows of a chip whose reads and writes reach different registers; `mask` has the address lines it decodes |
| `parts` | `{ name, width, lo, hi, low_bits }`: a value split over two registers |
| `fields.REGISTER` | Masks of its named bits |
| `values.REGISTER` | Named numbers it takes, such as commands |
| `reads` | What reads answer, in [reads](reads.md) |
| `indexed` | `select`, `data`, `names`: the last write to `select` picks the register `data` reaches, followed by `Machine.observe` |
| `writable` | How many registers from the first take writes |

## Labels

`data/labels/MACHINE.toml` names memory by what the machine's firmware keeps there. A machine
has these names only after `with_labels`, because a program may use the memory for itself.
`labels(machine, set)` is `{name: (address, bytes)}`.

| Machine | Sets |
|---|---|
| Any | `vectors`, the CPU's |
| `c64` | `ram`, `jumps` (the KERNAL's jump table), `kernal`, `basic` |
| `cbm1541`, `cbm1571` | `ram`, the DOS job queue |
| `kim1` | `ram`, `ports`, `monitor` (its routines) |
