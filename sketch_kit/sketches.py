"""Bloom filter, HyperLogLog and Count-Min Sketch (stdlib only)."""
from __future__ import annotations

import hashlib
import math
import struct


def _hash64(data, seed=0):
    if isinstance(data, str):
        data = data.encode("utf-8")
    digest = hashlib.blake2b(bytes(data) + struct.pack("<I", seed), digest_size=8).digest()
    return struct.unpack("<Q", digest)[0]


def _hashes(data, count, seed_base=0):
    """Double-hashing: k independent hashes from two 64-bit hashes."""
    h1 = _hash64(data, seed_base)
    h2 = _hash64(data, seed_base + 1) | 1  # odd step
    for i in range(count):
        yield (h1 + i * h2) & 0xFFFFFFFFFFFFFFFF


class BloomFilter:
    def __init__(self, capacity, fpr=0.01):
        if capacity <= 0:
            raise ValueError("capacity must be > 0")
        if not 0.0 < fpr < 1.0:
            raise ValueError("fpr must be in (0, 1)")
        self.capacity = int(capacity)
        self.fpr = float(fpr)
        m = math.ceil(-self.capacity * math.log(self.fpr) / (math.log(2) ** 2))
        self.size_bits = max(1, m)
        self.k = max(1, round((self.size_bits / self.capacity) * math.log(2)))
        self._bits = bytearray((self.size_bits + 7) // 8)
        self._items = 0

    def _positions(self, item):
        return [h % self.size_bits for h in _hashes(item, self.k, seed_base=11)]

    def add(self, item):
        byte = self._bits
        for pos in self._positions(item):
            byte[pos >> 3] |= 1 << (pos & 7)
        self._items += 1
        return self

    def __contains__(self, item):
        for pos in self._positions(item):
            if not (self._bits[pos >> 3] >> (pos & 7)) & 1:
                return False
        return True

    def estimated_fpr(self):
        density = self._set_bits() / self.size_bits
        return density ** self.k

    def _set_bits(self):
        return sum(bin(byte).count("1") for byte in self._bits)

    def stats(self):
        return {
            "capacity": self.capacity,
            "target_fpr": self.fpr,
            "size_bits": self.size_bits,
            "hash_count": self.k,
            "items_added": self._items,
            "set_bits": self._set_bits(),
            "estimated_fpr": round(self.estimated_fpr(), 6),
        }


class HyperLogLog:
    def __init__(self, bits=12):
        if not 4 <= bits <= 20:
            raise ValueError("bits must be 4..20")
        self.bits = int(bits)
        self.m = 1 << self.bits
        self.registers = [0] * self.m

    def add(self, item):
        h = _hash64(item, seed=101)
        index = h >> (64 - self.bits)
        remaining = (h << self.bits) & 0xFFFFFFFFFFFFFFFF
        # rank = position of leftmost 1-bit in remaining, plus 1 (1..64)
        if remaining == 0:
            rank = 65 - self.bits
        else:
            rank = 64 - remaining.bit_length() + 1
        if rank > self.registers[index]:
            self.registers[index] = rank
        return self

    def estimate(self):
        m = self.m
        alpha = 0.7213 / (1.0 + 1.079 / m)
        total = sum(2.0 ** (-r) for r in self.registers)
        raw = alpha * m * m / total if total else 0.0
        # small range correction: linear counting
        zeros = self.registers.count(0)
        if raw <= 2.5 * m and zeros > 0:
            return m * math.log(m / zeros)
        return raw

    def stats(self):
        return {
            "bits": self.bits,
            "registers": self.m,
            "estimated_cardinality": round(self.estimate(), 2),
            "theoretical_stderr": round(1.04 / math.sqrt(self.m), 4),
        }


class CountMinSketch:
    def __init__(self, width=256, depth=4):
        if width <= 0 or depth <= 0:
            raise ValueError("width and depth must be > 0")
        self.width = int(width)
        self.depth = int(depth)
        self.table = [[0] * self.width for _ in range(self.depth)]
        self.total = 0

    def add(self, item, count=1):
        if count < 0:
            raise ValueError("count must be >= 0")
        for row in range(self.depth):
            h = _hash64(item, seed=1000 + row)
            self.table[row][h % self.width] += count
        self.total += count
        return self

    def query(self, item):
        return min(
            self.table[row][_hash64(item, seed=1000 + row) % self.width]
            for row in range(self.depth)
        )

    def top(self, candidates):
        scored = [(c, self.query(c)) for c in candidates]
        scored.sort(key=lambda pair: (-pair[1], str(pair[0])))
        return scored

    def stats(self):
        return {
            "width": self.width,
            "depth": self.depth,
            "total_count": self.total,
            "epsilon": round(math.e / self.width, 6),
            "delta": round(math.exp(-self.depth), 6),
        }
