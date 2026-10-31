"""Impact in person-hour-equivalents (P2-6; research.md §10.6).

loss_rate[n] = pop * (1 + life_safety_multiplier * life_safety)
               + icu * icu_weight + txn * econ_weight
Impact(S) = sum_n hours_lost[S, n] * loss_rate[n]; each node counted once per compromised set
(union semantics come from the cascade matrix).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

from cityrisk.config import Assumptions
from cityrisk.models import Asset

if TYPE_CHECKING:
    from engine.state import CityState

FloatArray = npt.NDArray[np.float64]


def loss_rates(assets: list[Asset], a: Assumptions) -> FloatArray:
    return np.array(
        [
            x.population_served * (1.0 + a.life_safety_multiplier * x.life_safety)
            + x.icu_beds * a.icu_weight
            + x.txn_per_hr * a.econ_weight
            for x in assets
        ],
        dtype=np.float64,
    )


def impact(state: CityState, hours_lost: FloatArray) -> FloatArray:
    """Impact per row of ``hours_lost`` (shape [U, V]) in PHE.

    A row-wise sum (not a matrix product) so a set's impact is bit-identical whether it is computed
    alone or in a batch; cached impacts then never depend on call history (D-209).
    """
    result: FloatArray = (hours_lost * state.loss_rate[None, :]).sum(axis=1)
    return result
