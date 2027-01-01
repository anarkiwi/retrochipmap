# What reads answer

`machine(name).spaces["memory"].devices` is a `Model`: each register answers a set holding every
value the hardware may return, given the writes so far. An address without a register in the
model may answer any byte.

```python
from retrochipmap import State, machine

state = State(machine("c64").spaces["memory"].devices)
state.write(0xD020, 0x05, at=0)
state.read(0xD020)      # {0xF5}: the upper four bits are not connected
state.recur(0xD012)     # the sets that repeated reads each eventually answer from
```

A chip's `reads` rows split a register's bits into `latch`, which read as last written, `ones`,
which read 1, and `live`, which may be anything. `ack = true` marks a read that changes the chip.

| `kind` | Register |
|---|---|
| `latch` | Holds what was written |
| `write_only` | Does not read back |
| `counter` | Its `live` bits count through every value |
| `status` | Any byte |
| `rule` | A function in [`rules.py`](../retrochipmap/rules.py), named by `rule`, narrows the answer from the chip's state |

The Rust tables `VIC_READS`, `SID_READS`, `CIA1_READS` and `CIA2_READS` hold the masks and not
the rules. TIA, RIOT, MARIA, VIA, WD177x, ULA and AY reads are not described.

`Model.with_banks` copies a chip to more addresses, each copy with state of its own.
vagrant-moses tests the C64's model against its emulated chips.
