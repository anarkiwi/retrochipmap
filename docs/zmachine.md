# The Z-machine story file format

`retrochipmap.zmachine` and `retrochipmap::zmachine` give what each version from 1 to 8 of the
Z-machine fixes about a story file, from the
[Z-Machine Standards Document 1.1](https://inform-fiction.org/zmachine/standards/z1point1/),
whose sections the `S` numbers name. A virtual machine has no chips to place, so its map is the
layout of the file it runs: the same kind of fixed facts, in the same two languages. There is no
decoder and no interpreter here.

```python
from retrochipmap import ZKind, zmachine

form = zmachine.version(5)
form.address(0x1234)                                   # 0x48D0, a packed address
form.entry_bytes, form.word_bytes                      # 14, 6
zmachine.opcode(5, ZKind.VAR, 24).name                 # "not"
zmachine.HEADER_OBJECTS, zmachine.OP_BRANCH            # 0x0A, 0x02
```

```rust
use retrochipmap::zmachine::{self, Op};
use retrochipmap::{ZKind, ZOpcode};

const NOT: Option<ZOpcode> = zmachine::opcode(5, ZKind::Var, 24);
assert_eq!(NOT.unwrap().op, Op::Not);
assert_eq!(zmachine::version(3).unwrap().entry_bytes(), 9);
```

Everything in the Rust module is a `const` or a `const fn`, so a table built from it costs
nothing when the program runs.

## Versions

`version(n)` is a `ZVersion`, and `VERSIONS` has all eight.

| Field | Value | S |
|---|---|---|
| `packed_scale` | Bytes between packed addresses | 1.2.3 |
| `packed_offsets` | Packed addresses start at 8 times `HEADER_ROUTINES_OFFSET` or `HEADER_STRINGS_OFFSET` | 1.2.3 |
| `length_scale` | Bytes that `HEADER_LENGTH` counts | 11.1.6 |
| `kilobytes` | The longest story | 1.1.4 |
| `local_values` | A routine's header holds its locals' first values | 5.2.1 |
| `packed_main` | `HEADER_INITIAL_PC` is a packed routine | 5.4 |
| `attribute_bytes`, `link_bytes` | An object's flags, and each of its parent, sibling and child | 12.3 |
| `properties` | The highest property number, the words of defaults and the mask of a number | 12.2, 12.4 |
| `property_bytes` | The longest property | 12.4 |
| `alphabet` | The ZSCII codes of Z-characters 6 to 31 in A0, A1 and A2 | 3.5.3, 3.5.4 |
| `shift_lock` | Z-characters 2 and 3 shift and 4 and 5 lock | 3.2.2 |
| `abbreviations` | How many there are, 32 for each Z-character that starts one | 3.3 |
| `word_zchars` | Z-characters of a dictionary word | 3.7 |
| `own_tables` | The story may have an alphabet, a header extension and a Unicode table | 3.5.5, 3.8.5.2 |

`address(packed, offset)`, `attributes`, `objects`, `entry_bytes`, `defaults_bytes` and
`word_bytes` follow from these. A property's first byte holds its number in the bits of
`properties`. Where `link_bytes` is 1 the bits above hold its length less one. Otherwise bit 7
tells that a second byte holds the length in the same bits, 0 for 64, and without it bit 6 is the
length less one.

## Constants

| Prefix | What | S |
|---|---|---|
| `HEADER_` | Addresses of the header's fields. `HEADER_FIELDS` adds their sizes and first versions, `HEADER_BYTES` is the header's size | 11.1, appendix B |
| `EXTENSION_` | Words of the header extension table | 11.1.7 |
| `FLAGS1_`, `FLAGS2_`, `FLAGS3_` | Bits of the flags | 11.1 |
| `ZCHAR_` | Z-characters with a meaning of their own | 3.2 to 3.6 |
| `ZSCII_` | ZSCII codes, `ZSCII_EXTRA_BASE` to `ZSCII_EXTRA_END` those of `UNICODE` or the story's table | 3.8 |
| `OPERAND_` | Operand types | 4.2 |
| `OP_` | Bits of an encoding's `flags`, below | 14 |

`ALPHABET_V1` and `ALPHABET_V2` are the two alphabets, `UNICODE` the default extra characters,
`TEXT_END` the bit of a text's last word, `ROUTINE_LOCALS` the most locals and `OPCODE_EXTENDED`
the byte before an `EXT` opcode.

## Opcodes

`OPCODES` has a `ZOpcode` for each encoding: the operation's name, its `kind` (`TWO`, `ONE`,
`ZERO`, `VAR` or `EXT`), its number among that kind, the first and last version that have it, and
flags. `opcode(version, kind, number)` finds one and Python's `encodings(version, name)` lists
them. `OPS` names the operations, which Rust also has as the enum `Op`. Versions 7 and 8 have the
opcodes of version 5 (S 1, remarks).

| Flag | The encoding |
|---|---|
| `OP_STORE`, `OP_BRANCH`, `OP_TEXT` | Is followed by a store variable, a branch, text |
| `OP_WIDE` | Has two bytes of operand types |
| `OP_ENDS` | Never reaches the next instruction |
| `OP_JUMP` | Takes an offset to jump by |
| `OP_CALL`, `OP_CALLBACK2`, `OP_CALLBACK3` | Takes a packed routine as its first, third or fourth operand |
| `OP_READS`, `OP_WRITES` | Takes the number of a variable it reads or writes |
| `OP_STRING`, `OP_PACKED` | Takes the byte or packed address of a string |
| `OP_INFOCOM` | Is not in the Standard's table |

Two rows have `OP_INFOCOM`: `sound_effect` in versions 3 and 4, which the Standard gives to
version 5 and notes in one story of version 3, and `pop` as `EXT:21` in version 4, which Infocom's
stories of that version use. The Standard asks an interpreter to treat `0OP:12` after version 3 as
`nop` (S 15, `show_status`). The table leaves it out as the Standard's does.

## Checked against stories

`python -m tools.zstories PATH...` reads story files with nothing but these tables: the length and
checksum, the dictionary, the object tree and property lists, and every instruction, routine and
string it reaches from the first instruction. It lists what does not fit and the opcodes that no
story reached. Stories of versions 3, 4, 5, 6 and 8 bear out the rows for those versions. What
versions 1, 2 and 7 have rests on the Standard alone.
