//! Hardware maps of retro machines as constants: chip windows, registers, what reads answer,
//! banking and video timing, and the Z-machine's story file format. Each module is generated
//! from the TOML files the Python package reads.
#![no_std]

pub mod atari2600;
pub mod atari7800;
pub mod atarist;
pub mod c64;
pub mod cbm1541;
pub mod cbm1571;
pub mod cbm1581;
pub mod kim1;
pub mod spectrum128;
pub mod spectrum48;
pub mod vectrex;
pub mod zmachine;

/// A chip answers the addresses with `address & mask == base`, its `size` registers repeating.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Window {
    pub mask: u16,
    pub base: u16,
    pub size: u16,
}

impl Window {
    pub const fn new(mask: u16, base: u16, size: u16) -> Self {
        Self { mask, base, size }
    }

    /// Whether the chip answers `address`.
    #[inline(always)]
    pub const fn contains(self, address: u16) -> bool {
        address & self.mask == self.base
    }

    /// The offset of the register at `address`, which the chip answers.
    #[inline(always)]
    pub const fn register(self, address: u16) -> u16 {
        address & (self.size - 1)
    }

    /// The unmirrored address of the register at `address`.
    #[inline(always)]
    pub const fn canonical(self, address: u16) -> u16 {
        self.base | self.register(address)
    }
}

/// What a read answers: bits `latch` as last written, `ones` 1 and `live` any. `ack`: the read
/// changes the chip.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Read {
    pub latch: u8,
    pub ones: u8,
    pub live: u8,
    pub ack: bool,
}

impl Read {
    pub const fn new(latch: u8, ones: u8, live: u8, ack: bool) -> Self {
        Self {
            latch,
            ones,
            live,
            ack,
        }
    }
}

/// One video standard's CPU clock and frame. `kernal_latch` is the timer latch a C64's KERNAL
/// leaves for its interrupt, 0 elsewhere.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Video {
    pub clock_hz: u32,
    pub lines: u16,
    pub cycles_per_line: u16,
    pub kernal_latch: u16,
}

impl Video {
    pub const fn new(clock_hz: u32, lines: u16, cycles_per_line: u16, kernal_latch: u16) -> Self {
        Self {
            clock_hz,
            lines,
            cycles_per_line,
            kernal_latch,
        }
    }

    /// CPU cycles in one video frame.
    pub const fn cycles_per_frame(self) -> u32 {
        self.lines as u32 * self.cycles_per_line as u32
    }
}

/// The operand count of an opcode, or `Ext` for those after the extended byte.
#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum ZKind {
    Two,
    One,
    Zero,
    Var,
    Ext,
}

/// An operation's encoding from version `first` to `last`: its `number` among those of its
/// `kind`, and `flags` of the `OP_` bits.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ZOpcode {
    pub op: zmachine::Op,
    pub kind: ZKind,
    pub number: u8,
    pub first: u8,
    pub last: u8,
    pub flags: u16,
}

impl ZOpcode {
    pub const fn new(
        op: zmachine::Op,
        kind: ZKind,
        number: u8,
        first: u8,
        last: u8,
        flags: u16,
    ) -> Self {
        Self {
            op,
            kind,
            number,
            first,
            last,
            flags,
        }
    }

    /// Whether a version has the encoding.
    pub const fn covers(self, version: u8) -> bool {
        self.first <= version && version <= self.last
    }
}

/// What one version of the Z-machine story file format fixes, each field as docs/zmachine.md
/// tells.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ZVersion {
    pub number: u8,
    pub packed_scale: u8,
    pub packed_offsets: bool,
    pub length_scale: u8,
    pub kilobytes: u16,
    pub local_values: bool,
    pub packed_main: bool,
    pub attribute_bytes: u8,
    pub link_bytes: u8,
    pub properties: u8,
    pub property_bytes: u8,
    pub alphabet: &'static [u8; 78],
    pub shift_lock: bool,
    pub abbreviations: u8,
    pub word_zchars: u8,
    pub own_tables: bool,
}

impl ZVersion {
    /// The byte address of a packed one, `offset` being the header's word for its kind.
    pub const fn address(self, packed: u16, offset: u16) -> u32 {
        let offset = if self.packed_offsets { offset } else { 0 };
        self.packed_scale as u32 * packed as u32 + 8 * offset as u32
    }

    /// The number of attributes.
    pub const fn attributes(self) -> u8 {
        8 * self.attribute_bytes
    }

    /// The highest object number.
    pub const fn objects(self) -> u16 {
        u16::MAX >> (16 - 8 * self.link_bytes)
    }

    /// The size of an object's entry: attributes, parent, sibling, child and properties.
    pub const fn entry_bytes(self) -> u8 {
        self.attribute_bytes + 3 * self.link_bytes + 2
    }

    /// The size of the property defaults, which the entry of object 1 follows.
    pub const fn defaults_bytes(self) -> u8 {
        2 * self.properties
    }

    /// The size of a dictionary word's text.
    pub const fn word_bytes(self) -> u8 {
        self.word_zchars / 3 * 2
    }
}
