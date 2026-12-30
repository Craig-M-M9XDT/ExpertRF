"""Development CI: a missing graphical display is a failure, not a skip."""
import sys
import tkinter as tk
import unittest


def main():
    root = tk.Tk()
    try:
        print(f"Platform: {sys.platform}; Python: {sys.version}; Tk: "
              f"{root.tk.call('info', 'patchlevel')}")
    finally:
        root.destroy()
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.discover("."))
    permitted = {"Local owner-supplied packages required",
                 "Set M9XDT_COLLECTION to your local fixture folder"}
    if sys.platform == "win32":
        permitted.add("Requires POSIX ptys and pySerial")
    unexpected = [(str(test), reason) for test, reason in result.skipped
                  if reason not in permitted]
    if unexpected:
        print("Unexpected skipped tests:", unexpected)
    # Windows does not define the POSIX-only virtual serial test.
    minimum = 278 if sys.platform == "win32" else 279
    return int(not result.wasSuccessful() or bool(unexpected) or result.testsRun < minimum)


if __name__ == "__main__":
    raise SystemExit(main())
