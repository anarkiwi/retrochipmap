"""Video timing."""

from typing import NamedTuple


class Video(NamedTuple):
    """One video standard's CPU clock and frame. ``kernal_latch`` is the timer latch a C64's
    KERNAL leaves for its interrupt, 0 elsewhere."""

    clock_hz: int
    lines: int
    cycles_per_line: int
    kernal_latch: int = 0

    @property
    def cycles_per_frame(self) -> int:
        """CPU cycles in one video frame."""
        return self.lines * self.cycles_per_line

    @property
    def geometry(self) -> tuple[int, int]:
        """``(lines, cycles_per_line)``."""
        return self.lines, self.cycles_per_line
