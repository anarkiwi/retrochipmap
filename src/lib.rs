//! Hardware maps of retro machines as constants: chip windows, registers, what reads answer,
//! banking and video timing. Each machine's module is generated from the TOML files the Python
//! package reads.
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
