"""Shared serial status cadence; no desktop dependencies."""
POLL_INTERVAL=.2
TX_POLL_INTERVAL=.125
FAST_USB_MODELS=frozenset(("1.3K-FA","1.5K-FA","2K-FA"))

def telemetry_interval(endpoint,status,elapsed):
    if (endpoint.transport=="USB" and status and status[0] in FAST_USB_MODELS
            and status[2]=="TX" and status[-1]=="N / N" and elapsed<=.075):
        return TX_POLL_INTERVAL
    return POLL_INTERVAL
