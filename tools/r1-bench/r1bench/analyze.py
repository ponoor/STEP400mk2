# Copied from step-series-unified-firmware: tools/hil/hil/analyze.py (commit acaff3c).
# Changes after the copy:
# - only the digital segment and edge functions are kept
"""Digital In segments and edges."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Segments:
    start: np.ndarray  # int64, first sample of each segment
    value: np.ndarray  # uint32, sample value of each segment
    n_samples: int  # total samples covered
    rate: float  # samples per second

    @property
    def duration(self) -> float:
        return self.n_samples / self.rate


def segments_from_pairs(words: np.ndarray, rate: float) -> Segments:
    """Decodes compressed record data: value0, count0, value1, count1, ...
    where each value is held for count + 1 samples. Consecutive pairs with the same
    value (e.g. after a counter overflow) are merged."""
    words = np.asarray(words, dtype=np.uint32)
    if words.size % 2:
        raise ValueError("compressed data must have an even number of words")
    values = words[0::2]
    spans = words[1::2].astype(np.int64) + 1
    starts = np.concatenate(([0], np.cumsum(spans)[:-1])) if spans.size else np.zeros(0, np.int64)
    n = int(spans.sum())
    return _merge_equal(Segments(starts.astype(np.int64), values, n, rate))


def segments_from_samples(samples: np.ndarray, rate: float) -> Segments:
    """Builds segments from uncompressed samples."""
    samples = np.asarray(samples)
    if samples.size == 0:
        return Segments(np.zeros(0, np.int64), np.zeros(0, np.uint32), 0, rate)
    change = np.flatnonzero(samples[1:] != samples[:-1]) + 1
    starts = np.concatenate(([0], change)).astype(np.int64)
    return Segments(starts, samples[starts].astype(np.uint32), int(samples.size), rate)


def _merge_equal(seg: Segments) -> Segments:
    if seg.value.size < 2:
        return seg
    keep = np.concatenate(([True], seg.value[1:] != seg.value[:-1]))
    return Segments(seg.start[keep], seg.value[keep], seg.n_samples, seg.rate)


@dataclass
class Edges:
    rise: np.ndarray  # seconds
    fall: np.ndarray  # seconds
    initial: int  # level at t = 0
    final: int  # level at the end
    duration: float  # seconds covered by the capture

    @property
    def all(self) -> np.ndarray:
        return np.sort(np.concatenate((self.rise, self.fall)))


def bit_edges(seg: Segments, bit: int) -> Edges:
    level = ((seg.value >> np.uint32(bit)) & np.uint32(1)).astype(np.int8)
    if level.size == 0:
        return Edges(np.zeros(0), np.zeros(0), 0, 0, seg.duration)
    d = np.diff(level)
    t = seg.start[1:] / seg.rate
    return Edges(t[d > 0], t[d < 0], int(level[0]), int(level[-1]), seg.duration)
