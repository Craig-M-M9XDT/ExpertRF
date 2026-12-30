"""Development CI: a missing graphical display is a failure, not a skip."""
import gc
import os
import tempfile
import sys
import tkinter as tk
import unittest


class DesktopResult(unittest.TextTestResult):
    """Dispose of Tk reference cycles on the Tk owner thread between tests."""
    collect_widgets = False

    def startTest(self, test):
        # The suite drops the previous TestCase after stopTest returns. Collect
        # then, before the next test can start a network or USB worker. Tcl on
        # macOS aborts if a worker ends up finalising a dead interpreter.
        if self.collect_widgets:
            gc.collect()
        self.collect_widgets = getattr(sys.modules.get(type(test).__module__), "tk", None) is tk
        super().startTest(test)

    def stopTestRun(self):
        gc.collect()
        super().stopTestRun()


def main():
    root = tk.Tk()
    try:
        print(f"Platform: {sys.platform}; Python: {sys.version}; Tk: "
              f"{root.tk.call('info', 'patchlevel')}")
    finally:
        root.destroy()
    result = unittest.TextTestRunner(verbosity=2, resultclass=DesktopResult).run(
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
    minimum = 338 if sys.platform == "win32" else 339
    return int(not result.wasSuccessful() or bool(unexpected) or result.testsRun < minimum)


if __name__ == "__main__":
    # GUI tests must never read or overwrite an operator's saved preferences.
    with tempfile.TemporaryDirectory(prefix="expertrf-ci-") as config:
        os.environ["APPDATA"] = config
        os.environ["XDG_CONFIG_HOME"] = config
        raise SystemExit(main())
