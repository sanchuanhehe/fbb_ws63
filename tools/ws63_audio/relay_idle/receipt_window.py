"""Bind the archived solo reader to this run, without moving prior reads.

Use once at process entry after loading a pinned relay_idle driver. Its
quarantine instance owns a private copy of solo. No path supplied by a CLI.
"""


def bind(driver):
    q = driver.q
    previous = q.A / "relay-idle-window-20261228"
    current = q.A / "relay-idle-window-20261229"
    if (q.PREVIOUS != previous or q.R != current or q.S != current / "board"
            or q.solo.WINDOW != previous.name or current.resolve() != current
            or previous.resolve() != previous or not q.S.is_dir()):
        raise ValueError("unexpected IDLE readback directories")
    # PREVIOUS was bound on import. Only solo.evidence's post-install path
    # changes. Keep the two old passes, all fingerprints and readback gates.
    q.solo.WINDOW = current.name
    return driver
