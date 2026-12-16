"""Small independent reproduction of the two inventory paths."""
import json
import sys


def observe(mode):
    capacity = 30
    preview_limit = {"stale": 20, "upgrade": capacity}[mode]
    return {"stock": min(20 + 5, capacity), "preview": min(20 + 5, preview_limit)}


if __name__ == "__main__":
    print(json.dumps(observe(sys.argv[1])))
