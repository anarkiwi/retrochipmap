use retrochipmap::c64::{region, Region};
use retrochipmap::{atari7800, atarist, c64, cbm1541, cbm1571, cbm1581};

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
