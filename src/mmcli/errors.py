"""One error type for every failure the CLI reports; the exit code is part of the contract.

2 = bad usage or configuration, 3 = a safety rule refused the action,
4 = the server answered with an error, 5 = the network failed.
"""

from __future__ import annotations

USAGE = 2
REFUSED = 3
HTTP = 4
NETWORK = 5


class MMError(Exception):
    """A failure to report as ``mm: <message>`` and exit with ``code``."""

    def __init__(self, message: str, code: int = USAGE) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
