import numpy as np
import pytest

from wem2027.balance import regional_balance_residual
from wem2027.demo import DEMO_LABEL, build_synthetic_demo_data
from wem2027.optimize import solve


def test_synthetic_demo_is_labelled_and_balances() -> None:
    data = build_synthetic_demo_data()
    result = solve(data)

    assert "SYNTHETIC" in DEMO_LABEL
    assert result.is_optimal
    assert result.production is not None
    assert result.shipments is not None
    assert result.shortage is not None
    assert np.allclose(
        regional_balance_residual(
            data, result.production, result.shipments, result.shortage
        ),
        0.0,
        atol=1e-7,
    )
    assert result.shortage.sum() == pytest.approx(0.0)


def test_demo_scenario_multipliers_scale_inputs() -> None:
    baseline = build_synthetic_demo_data()
    scenario = build_synthetic_demo_data(demand_scale=1.2, capacity_scale=0.8)

    assert np.allclose(scenario.demand, baseline.demand * 1.2)
    assert np.allclose(
        scenario.production_capacity, baseline.production_capacity * 0.8
    )
    assert np.allclose(
        scenario.resource_available, baseline.resource_available * 0.8
    )


@pytest.mark.parametrize(
    ("demand_scale", "capacity_scale"),
    [(0.0, 1.0), (1.0, 0.0), (-1.0, 1.0), (1.0, float("inf"))],
)
def test_demo_rejects_invalid_scenario_multipliers(
    demand_scale: float, capacity_scale: float
) -> None:
    with pytest.raises(ValueError):
        build_synthetic_demo_data(
            demand_scale=demand_scale, capacity_scale=capacity_scale
        )
