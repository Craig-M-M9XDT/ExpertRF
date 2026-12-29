"""Avoid redundant Tk writes on the UI thread while preserving state changes."""


class DisplayUpdates:
    """Cache values written by the monitor; not a source of amplifier state.

    Only use on widgets whose corresponding properties are owned by the
    monitor's render path. A failed Tk write must never populate the cache.
    """
    def __init__(self):
        self._options = {}
        self._enabled = {}

    def configure(self, widget, **options):
        previous = self._options.setdefault(widget, {})
        changed = {key: val for key, val in options.items()
                   if key not in previous or previous[key] != val}
        if changed:
            widget.configure(**changed)
            previous.update(changed)

    def enabled(self, widget, enabled):
        enabled = bool(enabled)
        if self._enabled.get(widget) != enabled:
            widget.state(["!disabled"] if enabled else ["disabled"])
            self._enabled[widget] = enabled
