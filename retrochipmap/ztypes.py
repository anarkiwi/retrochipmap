"""The records of the Z-machine story file format."""

from enum import IntEnum
from typing import NamedTuple


class ZKind(IntEnum):
    """The operand count of an opcode, or ``EXT`` for those after the extended byte."""

    TWO = 0
    ONE = 1
    ZERO = 2
    VAR = 3
    EXT = 4


class ZVersion(NamedTuple):
    """What one version of the format fixes, each field as docs/zmachine.md tells."""

    number: int
    packed_scale: int
    packed_offsets: bool
    length_scale: int
    kilobytes: int
    local_values: bool
    packed_main: bool
    attribute_bytes: int
    link_bytes: int
    properties: int
    property_bytes: int
    alphabet: bytes
    shift_lock: bool
    abbreviations: int
    word_zchars: int
    own_tables: bool

    def address(self, packed: int, offset: int = 0) -> int:
        """The byte address of a packed one, ``offset`` being the header's word for its kind."""
        return self.packed_scale * packed + 8 * offset * self.packed_offsets

    @property
    def attributes(self) -> int:
        """The number of attributes."""
        return 8 * self.attribute_bytes

    @property
    def objects(self) -> int:
        """The highest object number."""
        return (1 << 8 * self.link_bytes) - 1

    @property
    def entry_bytes(self) -> int:
        """The size of an object's entry: attributes, parent, sibling, child and properties."""
        return self.attribute_bytes + 3 * self.link_bytes + 2

    @property
    def defaults_bytes(self) -> int:
        """The size of the property defaults, which the entry of object 1 follows."""
        return 2 * self.properties

    @property
    def word_bytes(self) -> int:
        """The size of a dictionary word's text."""
        return self.word_zchars // 3 * 2


class ZOpcode(NamedTuple):
    """An operation's encoding from version ``first`` to ``last``: its ``number`` among those of
    its ``kind``, and ``flags`` of the ``OP_`` bits."""

    name: str
    kind: ZKind
    number: int
    first: int
    last: int
    flags: int
