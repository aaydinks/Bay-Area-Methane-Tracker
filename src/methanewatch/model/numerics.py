"""Exact arithmetic in compiled model code, so a fit can be repeated (decision record 0043).

The sampler runs model code that PyTensor compiles with Numba and keeps in a cache on disk.
PyTensor's default lets the compiler reorder floating-point sums ("fast math"). The reordering
it picks depends on how much of the code was already in the cache, so the same fit, with the
same seed, gave different draws on a clean machine, on a machine that had run it before, and
on one that had run only part of it. The differences were the size of sampling noise, but a
published number could not be reproduced from a clean checkout.

With fast math off the arithmetic is the same however the code was compiled, and the draws
repeat exactly. Importing this module turns it off; ``model.persistence`` imports it, and
every fit goes through there.
"""

from __future__ import annotations

from importlib import metadata

import pytensor


def exact_arithmetic() -> None:
    """Turn off fast math for model code compiled from here on."""
    pytensor.config.numba__fastmath = False


def settings() -> dict:
    """What a run manifest records about how model code is compiled and sampled."""

    def version(package: str) -> str | None:
        try:
            return metadata.version(package)
        except metadata.PackageNotFoundError:
            return None

    return {
        "numba_fastmath": bool(pytensor.config.numba__fastmath),
        "nutpie": version("nutpie"),
        "numba": version("numba"),
    }


exact_arithmetic()
