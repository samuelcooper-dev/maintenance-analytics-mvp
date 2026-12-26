"""Starting the API must not load the slow libraries. Usage: python -m backend.tests.test_startup"""
import sys


def test_startup():
    import backend.api  # noqa: F401
    loaded = [name for name in ("pandas", "numpy", "resend") if name in sys.modules]
    assert not loaded, f"loaded at startup: {loaded}"


if __name__ == "__main__":
    test_startup()
    print("PASS")
