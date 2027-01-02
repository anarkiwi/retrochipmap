use retrochipmap::c64::{region, Region};
use retrochipmap::zmachine::{self, Op};
use retrochipmap::{atari7800, atarist, c64, cbm1541, cbm1571, cbm1581, ZKind, ZOpcode};

#[test]
fn windows() {
    let sid = c64::SID_WINDOW;
    assert!(sid.contains(0xD7FF) && !sid.contains(0xD800) && !sid.contains(0xD3FF));
    assert_eq!(
        (sid.register(0xD5F8), sid.canonical(0xD5F8)),
        (0x18, 0xD418)
    );
    assert!(
        [0x1800, 0x3800, 0x5800, 0x7BFF].map(|a| cbm1541::VIA1_WINDOW.contains(a)) == [true; 4]
    );
    assert!(!cbm1541::VIA1_WINDOW.contains(0x9800));
    assert!(cbm1571::CIA_WINDOW.contains(0x7FFF) && !cbm1581::CIA_WINDOW.contains(0x7FFF));
}

#[test]
fn banking() {
    for bits in 0..8u8 {
        let (loram, hiram, charen) = (bits & 1 != 0, bits & 2 != 0, bits & 4 != 0);
        assert_eq!(region(bits, 0xA000) == Region::Basic, loram && hiram);
        assert_eq!(region(bits, 0xE000) == Region::Kernal, hiram);
        assert_eq!(
            region(bits, 0xDFFF) == Region::Io,
            charen && (loram || hiram)
        );
        assert_eq!(
            region(bits, 0xD000) == Region::Chargen,
            !charen && (loram || hiram)
        );
        assert_eq!(region(bits, 0xC000), Region::Ram);
    }
}

#[test]
fn reads_and_timing() {
    assert_eq!(c64::VIC_READS[0x20].ones, 0xF0);
    assert_eq!(c64::VIC_READS[0x19].ones, 0x70);
    assert_eq!(c64::VIC_READS[0x3F].ones, 0xFF);
    assert!(c64::CIA1_READS[0x0D].ack && !c64::CIA1_READS[1].ack && c64::CIA2_READS[1].ack);
    assert_eq!(c64::PAL.cycles_per_frame(), 19656);
    assert_eq!((atari7800::AUDC0, atari7800::INTIM), (0x15, 0x284));
    assert_eq!(
        (atarist::YM_SELECT, atarist::MFP_IERA),
        (0xFF8800, 0xFFFA07)
    );
}

const NOT: Option<ZOpcode> = zmachine::opcode(5, ZKind::Var, 24);
const SLOTS: usize = {
    let (mut slots, mut n) = (0, 0);
    while n < zmachine::OPCODES.len() {
        slots += zmachine::OPCODES[n].covers(3) as usize;
        n += 1;
    }
    slots
};

#[test]
fn zmachine_format() {
    let [v3, v6, v8] = [3, 6, 8].map(|n| zmachine::version(n).unwrap());
    assert_eq!(
        (v3.entry_bytes(), v3.defaults_bytes(), v3.word_bytes()),
        (9, 62, 4)
    );
    assert_eq!(
        (v8.entry_bytes(), v8.objects(), v8.attributes()),
        (14, 65535, 48)
    );
    assert_eq!(
        [
            v3.address(0x8000, 7),
            v6.address(0x100, 0x200),
            v8.address(0xFFFF, 7)
        ],
        [0x10000, 0x1400, 0x7FFF8]
    );
    assert!(zmachine::version(0).is_none() && zmachine::version(9).is_none());
    assert_eq!(v3.alphabet[26 + 12 - zmachine::ZCHAR_LETTER as usize], b'G');
    assert_eq!(v3.alphabet[53], zmachine::ZSCII_NEWLINE);
    assert_eq!(zmachine::UNICODE.chars().nth(220 - 155), Some('\u{153}'));
    assert_eq!(
        (zmachine::HEADER_BYTES, zmachine::HEADER_LENGTH),
        (64, 0x1A)
    );
}

#[test]
fn zmachine_opcodes() {
    let not = NOT.unwrap();
    assert_eq!((not.op, not.op.name()), (Op::Not, "not"));
    assert_eq!(not.flags, zmachine::OP_STORE);
    assert_eq!((SLOTS, Op::COUNT), (68, 120));
    assert!(zmachine::opcode(4, ZKind::Zero, 12).is_none());
    let pull = |version| zmachine::opcode(version, ZKind::Var, 9).unwrap().flags;
    assert_eq!(
        [pull(5), pull(6), pull(7)],
        [zmachine::OP_WRITES, zmachine::OP_STORE, zmachine::OP_WRITES]
    );
    let names = zmachine::OPCODES.map(|row| zmachine::OPS[row.op as usize]);
    assert_eq!((names[0], names[129]), ("je", "buffer_screen"));
}
