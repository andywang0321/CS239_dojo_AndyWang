from solution import shout

CASES: list[tuple[str, str]] = [
    ("dojo", "DOJO"),
    ("", ""),
    ("mixed Case", "MIXED CASE"),
]


def main() -> int:
    failures = 0
    for text, expected in CASES:
        try:
            got = shout(text)
        except NotImplementedError:
            got = "<not implemented>"
        if got != expected:
            failures += 1
            print(f"FAIL shout({text!r}) -> {got!r}, expected {expected!r}")
        else:
            print(f"ok   shout({text!r})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
