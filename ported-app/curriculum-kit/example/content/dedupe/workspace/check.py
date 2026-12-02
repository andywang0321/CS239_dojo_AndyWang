from solution import dedupe

CASES: list[tuple[list[str], list[str]]] = [
    ([], []),
    (["a", "b", "a"], ["a", "b"]),
    (["x", "x", "x"], ["x"]),
]


def main() -> int:
    failures = 0
    for items, expected in CASES:
        try:
            got = dedupe(items)
        except NotImplementedError:
            got = None
        if got != expected:
            failures += 1
            print(f"FAIL dedupe({items!r}) -> {got!r}, expected {expected!r}")
        else:
            print(f"ok   dedupe({items!r})")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
