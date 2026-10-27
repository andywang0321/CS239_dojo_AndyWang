from dojo import __version__
from dojo.domain.ids import Assurance, Grade, Outcome


def test_version() -> None:
    assert __version__ == "0.1.0"


def test_vocabulary_is_subject_agnostic() -> None:
    assert Outcome.PASS.value == "pass"
    assert Assurance.MACHINE.value == "machine"
    assert Grade is not None
