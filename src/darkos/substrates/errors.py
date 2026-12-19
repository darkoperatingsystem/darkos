"""Errors raised by the substrate adapter layer."""


class SubstrateUnavailable(RuntimeError):
    """A substrate could not be invoked (missing, untrusted, timed out, or it failed).

    Bridges catch this, log it, and degrade to their documented structural fallback.
    """
