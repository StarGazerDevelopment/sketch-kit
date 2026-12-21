# sketch-kit

Dependency-free **probabilistic data structures** in pure Python (3.8+
stdlib only): Bloom filter, HyperLogLog cardinality estimator, and Count-Min
Sketch heavy-hitter counter — each with its theoretical error bound documented
and checked in tests.

Useful for streaming dedupe, "have I seen this URL/example before?", unique
user/example counting, and frequency estimation over large streams where exact
sets don't fit in RAM.

## Usage

```bash
python -m sketch_kit bloom --capacity 10000 --fpr 0.01 --add a,b,c --check a,z
python -m sketch_kit hll --items a,b,c,d,e,a,b --bits 12
python -m sketch_kit cms --items a,a,a,b,c --width 64 --depth 4 --top 2
```

Library:

```python
from sketch_kit import BloomFilter, HyperLogLog, CountMinSketch

bf = BloomFilter(capacity=1000, fpr=0.01)
bf.add("x"); assert "x" in bf and "y" not in bf

hll = HyperLogLog(bits=12)
for x in stream: hll.add(x)
hll.estimate()

cms = CountMinSketch(width=256, depth=4)
for x in stream: cms.add(x)
cms.query("a"); cms.top(["a", "b", "c"])
```

## Design and honest bounds

| structure | parameters | guarantee |
|---|---|---|
| BloomFilter | capacity n, false-positive rate p | size m = ⌈−n ln p / (ln 2)²⌉ bits, k = ⌈(m/n) ln 2⌉ hashes; no false negatives, FPR ≈ p at n items |
| HyperLogLog | m = 2^bits registers | standard error ≈ 1.04/√m (bits=12 → 16.25% theoretical; test measured ~5% on 10k items — single run varies) |
| CountMinSketch | width w, depth d | overestimates by at most ε·N with probability ≥ 1−δ when w = ⌈e/ε⌉, d = ⌈ln(1/δ)⌉ |

All three use sha256-derived hashes (deterministic, no external hash libs).

## Honest scope

- These are probabilistic: Bloom can have false positives (never false
  negatives), HLL is an estimate, CMS can overestimate.
- Bloom filter does not support deletion (no counting bloom variant yet).
- HLL uses the standard bias-free harmonic-mean estimator with linear counting
  for small cardinalities; accuracy at very small cardinalities (< 2.5 m) is
  good, and the tests show what this implementation actually measures.
- Memory is proportional to the parameters, not to item count.

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests cover Bloom no-false-negatives + measured FPR near target, HLL accuracy
on 1k/10k streams and small-cardinality exactness, CMS error bound with
planted heavy hitters, parameter validation, and the CLI.

## License

MIT
