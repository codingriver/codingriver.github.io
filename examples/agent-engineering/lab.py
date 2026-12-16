"""Run one chapter from a distribution or source checkout."""
from importlib import import_module
import sys

VOLUMES = [
    ("govern", "scope memory feedback audit"),
    ("context", "spaces sources checkpoint permissions"),
    ("shop", "plan verify owners recover"),
    ("evaluate", "baseline compare onboarding"),
]


def main(number):
    volume, task = divmod(number - 6, 4)
    if not 6 <= number <= 20:
        raise SystemExit("Choose a chapter from 06 to 20")
    module, names = VOLUMES[volume]
    try:
        lab = import_module("labs." + module)
    except ModuleNotFoundError as exc:
        if exc.name != "labs." + module:
            raise
        raise SystemExit("This chapter requires a later volume.") from exc
    getattr(lab, names.split()[task])()


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        raise SystemExit("Usage: python lab.py CHAPTER")
    main(int(sys.argv[1]))
