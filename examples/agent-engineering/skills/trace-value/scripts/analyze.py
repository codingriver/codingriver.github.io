"""Compare observed counts from a single transfer. Does not read or edit the project."""
import argparse


def main():
    parser = argparse.ArgumentParser()
    for name in ("stock_before", "stock_after", "ground_before", "ground_after"):
        parser.add_argument(name, type=int)
    parser.add_argument("toast", help="observed increment, or none for no notification")
    args = parser.parse_args()
    try:
        toast = None if args.toast == "none" else int(args.toast)
    except ValueError:
        parser.error("expected an integer or none")
    if any(n < 0 for n in (args.stock_before, args.stock_after, args.ground_before, args.ground_after)):
        parser.error("negative input count")
    gain = args.stock_after - args.stock_before
    removed = args.ground_before - args.ground_after
    print(f"gain={gain} removed={removed} toast={args.toast}")
    return 0 if gain == removed >= 0 and toast == (gain or None) else 1


if __name__ == "__main__":
    raise SystemExit(main())
