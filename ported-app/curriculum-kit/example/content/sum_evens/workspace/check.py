from solution import sum_evens

CASES: list[tuple[list[int], int]] = [
    ([], 0),
    ([1, 2, 3, 4], 6),
    ([-2, 5, -4], -6),
]


def main() -> int:
    failures = 0
    for numbers, expected in CASES:
        try:
            got = sum_evens(numbers)
        except NotImplementedError:
            got = None
        if got != expected:
            failures += 1
            print(f"FAIL sum_evens({numbers!r}) -> {got!r}, expected {expected!r}")
        else:
            print(f"ok   sum_evens({numbers!r})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
