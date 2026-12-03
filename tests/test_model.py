import numpy as np
import pytest

from wem2027.balance import regional_balance_residual
from wem2027.optimize import solve
from wem2027.schema import ModelData


def make_data() -> ModelData:
    return ModelData(
        regions=("A", "B"),
        products=("grain",),
        resources=("land",),
        demand=[[4.0], [4.0]],
        production_capacity=[[8.0], [0.0]],
        production_cost=[[2.0], [3.0]],
        transport_cost=[[[0.0], [1.0]], [[1.0], [0.0]]],
        resource_use=[[[1.0]], [[1.0]]],
        resource_available=[[8.0], [8.0]],
        shortage_penalty=[100.0],
        allowed_routes=np.ones((2, 2, 1), dtype=bool),
    )


def test_optimizer_fulfils_demand_with_trade() -> None:
    data = make_data()
    result = solve(data)
    assert result.is_optimal
    assert result.production is not None
    assert result.shipments is not None
    assert result.shortage is not None
    assert result.production[0, 0] == pytest.approx(8.0)
    assert result.shipments[0, 1, 0] == pytest.approx(4.0)
    assert result.shortage.sum() == pytest.approx(0.0)
    assert np.allclose(
        regional_balance_residual(data, result.production, result.shipments, result.shortage),
        0.0,
    )


def test_shortage_reported_when_global_capacity_is_insufficient() -> None:
    data = make_data()
    constrained = ModelData(
        **{
            **data.__dict__,
            "production_capacity": np.array([[3.0], [0.0]]),
            "resource_available": np.array([[3.0], [8.0]]),
        }
    )
    result = solve(constrained)
    assert result.is_optimal
    assert result.shortage.sum() == pytest.approx(5.0)


def test_invalid_negative_demand_rejected() -> None:
    data = make_data()
    with pytest.raises(ValueError):
        ModelData(**{**data.__dict__, "demand": np.array([[-1.0], [4.0]])})
