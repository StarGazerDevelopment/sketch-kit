"""CLI for sketch-kit (stdlib only)."""
from __future__ import annotations

import argparse
import json
import sys

from sketch_kit.sketches import BloomFilter, CountMinSketch, HyperLogLog


def _items(text):
    return [part for part in text.split(",") if part != ""]


def build_parser():
    parser = argparse.ArgumentParser(prog="sketch-kit", description="Bloom filter, HyperLogLog and Count-Min Sketch.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("bloom")
    p.add_argument("--capacity", type=int, required=True)
    p.add_argument("--fpr", type=float, default=0.01)
    p.add_argument("--add", default="")
    p.add_argument("--check", default="")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("hll")
    p.add_argument("--items", required=True)
    p.add_argument("--bits", type=int, default=12)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("cms")
    p.add_argument("--items", required=True)
    p.add_argument("--width", type=int, default=64)
    p.add_argument("--depth", type=int, default=4)
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--json", action="store_true")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "bloom":
            bf = BloomFilter(args.capacity, args.fpr)
            for item in _items(args.add):
                bf.add(item)
            checks = {item: (item in bf) for item in _items(args.check)}
            result = {"stats": bf.stats(), "membership": checks}
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                stats = bf.stats()
                print(f"bloom: {stats['size_bits']} bits, k={stats['hash_count']}, "
                      f"items={stats['items_added']}, est_fpr={stats['estimated_fpr']:.4f}")
                for item, present in checks.items():
                    print(f"  {item}: {'maybe' if present else 'no'}")
            return 0
        if args.command == "hll":
            hll = HyperLogLog(bits=args.bits)
            items = _items(args.items)
            for item in items:
                hll.add(item)
            stats = hll.stats()
            stats["distinct_items_fed"] = len(set(items))
            if args.json:
                print(json.dumps(stats, indent=2))
            else:
                print(f"hll: registers={stats['registers']} estimate={stats['estimated_cardinality']} "
                      f"(true distinct: {stats['distinct_items_fed']}, theoretical stderr "
                      f"{stats['theoretical_stderr']:.3f})")
            return 0
        if args.command == "cms":
            cms = CountMinSketch(width=args.width, depth=args.depth)
            items = _items(args.items)
            for item in items:
                cms.add(item)
            candidates = sorted(set(items))
            top = cms.top(candidates)[: args.top]
            result = {
                "stats": cms.stats(),
                "top": [{"item": item, "estimated_count": count} for item, count in top],
                "true_counts": {item: items.count(item) for item, _ in top},
            }
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(f"count-min: width={args.width} depth={args.depth} "
                      f"epsilon<={result['stats']['epsilon']} delta<={result['stats']['delta']}")
                for row in result["top"]:
                    true = result["true_counts"][row["item"]]
                    print(f"  {row['item']}: est={row['estimated_count']} true={true}")
            return 0
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
