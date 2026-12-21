import io
import json
import math
import random
import unittest
from contextlib import redirect_stdout

from sketch_kit.cli import main
from sketch_kit.sketches import BloomFilter, CountMinSketch, HyperLogLog


class TestBloom(unittest.TestCase):
    def test_no_false_negatives_and_fpr_near_target(self):
        capacity = 2000
        bf = BloomFilter(capacity, fpr=0.01)
        inserted = [f"item-{i}" for i in range(capacity)]
        for item in inserted:
            bf.add(item)
        self.assertTrue(all(item in bf for item in inserted))
        probes = [f"probe-{i}" for i in range(10_000)]
        fp = sum(1 for p in probes if p in bf)
        measured_fpr = fp / len(probes)
        # theoretical sizing aims at 0.01; allow statistical slack
        self.assertLess(measured_fpr, 0.03, msg=f"measured fpr {measured_fpr}")
        stats = bf.stats()
        self.assertEqual(stats["items_added"], capacity)
        self.assertGreater(stats["size_bits"], capacity)
        self.assertGreaterEqual(stats["hash_count"], 1)

    def test_params_and_errors(self):
        with self.assertRaises(ValueError):
            BloomFilter(0)
        with self.assertRaises(ValueError):
            BloomFilter(100, fpr=1.5)
        with self.assertRaises(ValueError):
            BloomFilter(100, fpr=0.0)
        bf = BloomFilter(10, 0.05)
        self.assertNotIn("x", bf)
        bf.add("x")
        self.assertIn("x", bf)


class TestHyperLogLog(unittest.TestCase):
    def test_small_cardinality_exactish(self):
        hll = HyperLogLog(bits=8)
        for i in range(5):
            hll.add(f"x{i}")
        est = hll.estimate()
        self.assertAlmostEqual(est, 5, delta=1)

    def test_larger_stream_accuracy(self):
        hll = HyperLogLog(bits=12)
        n = 10_000
        for i in range(n):
            hll.add(f"user-{i}")
        est = hll.estimate()
        rel_error = abs(est - n) / n
        self.assertLess(rel_error, 0.15, msg=f"estimate {est} for {n}")
        # duplicates do not increase cardinality
        for i in range(1000):
            hll.add(f"user-{i}")
        self.assertLess(abs(hll.estimate() - est) / max(est, 1), 0.05)

    def test_bits_validation(self):
        with self.assertRaises(ValueError):
            HyperLogLog(bits=2)
        with self.assertRaises(ValueError):
            HyperLogLog(bits=21)
        stats = HyperLogLog(bits=10).stats()
        self.assertEqual(stats["registers"], 1024)
        self.assertGreater(stats["theoretical_stderr"], 0)


class TestCountMin(unittest.TestCase):
    def test_error_bound_with_heavy_hitters(self):
        rng = random.Random(3)
        cms = CountMinSketch(width=256, depth=4)
        counts = {}
        n = 20_000
        for _ in range(n):
            # planted heavy hitters plus a long tail
            if rng.random() < 0.5:
                item = rng.choice(["heavy-a", "heavy-b", "heavy-c"])
            else:
                item = f"tail-{rng.randrange(5000)}"
            cms.add(item)
            counts[item] = counts.get(item, 0) + 1
        heavy_true = {item: counts[item] for item in ["heavy-a", "heavy-b", "heavy-c"]}
        heavy_est = {item: cms.query(item) for item in heavy_true}
        for item, true in heavy_true.items():
            # Count-Min never underestimates
            self.assertGreaterEqual(heavy_est[item], true)
            self.assertLessEqual(heavy_est[item] - true, 0.05 * n, msg=item)
        top = [item for item, _ in cms.top(sorted(counts))[:3]]
        self.assertEqual(set(top), {"heavy-a", "heavy-b", "heavy-c"})

    def test_zero_and_validation(self):
        cms = CountMinSketch(width=32, depth=2)
        self.assertEqual(cms.query("never-seen"), 0)
        cms.add("a", 5)
        self.assertEqual(cms.query("a"), 5)
        self.assertEqual(cms.total, 5)
        with self.assertRaises(ValueError):
            CountMinSketch(width=0)
        with self.assertRaises(ValueError):
            CountMinSketch(depth=0)
        with self.assertRaises(ValueError):
            cms.add("b", -1)


class TestCli(unittest.TestCase):
    def test_commands(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["bloom", "--capacity", "100", "--add", "a,b", "--check", "a,z", "--json"])
        self.assertEqual(rc, 0)
        result = json.loads(buf.getvalue())
        self.assertTrue(result["membership"]["a"])
        self.assertFalse(result["membership"]["z"])

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["hll", "--items", "a,b,c,a", "--bits", "12", "--json"])
        self.assertEqual(rc, 0)
        stats = json.loads(buf.getvalue())
        self.assertEqual(stats["distinct_items_fed"], 3)
        self.assertAlmostEqual(stats["estimated_cardinality"], 3, delta=2)

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["cms", "--items", "a,a,b,c", "--width", "32", "--depth", "3", "--json"])
        self.assertEqual(rc, 0)
        result = json.loads(buf.getvalue())
        self.assertEqual(result["top"][0]["item"], "a")
        self.assertEqual(result["top"][0]["estimated_count"], 2)

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["cms", "--items", "a,a,b", "--width", "16"])
        self.assertEqual(rc, 0)
        self.assertIn("count-min", buf.getvalue())

        self.assertEqual(main(["bloom", "--capacity", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
