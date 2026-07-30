"""Unit tests for the Advisor's money model.

These formulas decide every rupee the module reports, so they are tested against
hand-computed values rather than against themselves.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import (  # noqa: E402
    CO2_FACTOR,
    DIESEL_PRICE_INR_PER_LITRE,
    IDLE_FUEL_FRACTION,
    OVERDUE_PENALTY_MULTIPLIER,
    SERVICE_COST_INR,
    TRANSFER_COST_PER_KM_INR,
    TRANSFER_MOBILISATION_INR,
    TRUCK_CO2_KG_PER_KM,
)
from utils.economics import (  # noqa: E402
    avoided_hire_inr,
    excess_fuel_litres,
    excess_idle_litres,
    expected_penalty_inr,
    fuel_co2_kg,
    fuel_cost_inr,
    haulage_cost_inr,
    idle_co2_kg,
    idle_cost_inr,
    idle_fraction,
    service_net_saving_inr,
    transport_co2_kg,
)


class TestIdleFraction:
    def test_full_utilization_wastes_nothing(self):
        assert idle_fraction(100.0) == 0.0

    def test_zero_utilization_wastes_everything(self):
        assert idle_fraction(0.0) == 1.0

    @pytest.mark.parametrize("util", [-10.0, 150.0, None])
    def test_clamped_and_none_safe(self, util):
        assert 0.0 <= idle_fraction(util) <= 1.0


class TestIdleCost:
    def test_matches_analytics_formula(self):
        # 10000/day x 14 days x (1 - 0.75) = 35000
        assert idle_cost_inr(10000, 14, 75.0) == 35000

    def test_fully_utilized_costs_nothing(self):
        assert idle_cost_inr(10000, 14, 100.0) == 0

    def test_negative_days_do_not_produce_credit(self):
        assert idle_cost_inr(10000, -5, 50.0) == 0


class TestHaulage:
    def test_distance_plus_mobilisation(self):
        expected = round(300 * TRANSFER_COST_PER_KM_INR + TRANSFER_MOBILISATION_INR)
        assert haulage_cost_inr(300) == expected

    def test_zero_distance_still_costs_mobilisation(self):
        assert haulage_cost_inr(0) == TRANSFER_MOBILISATION_INR


class TestAvoidedHire:
    def test_plain_hire(self):
        assert avoided_hire_inr(9000, 13) == 117000

    def test_premium_applies(self):
        assert avoided_hire_inr(9000, 13, premium=1.35) == round(9000 * 13 * 1.35)


class TestCarbon:
    def test_idle_co2_mirrors_carbon_endpoint(self):
        assert idle_co2_kg(1000.0, 60.0) == 400.0

    def test_transport_co2_scales_with_distance(self):
        assert transport_co2_kg(100) == round(100 * TRUCK_CO2_KG_PER_KM, 1)

    def test_fuel_co2_uses_ipcc_factor(self):
        assert fuel_co2_kg(100) == round(100 * CO2_FACTOR, 1)


class TestFuel:
    def test_excess_is_measured_against_oem(self):
        # (18 - 12) L/h x 8 h/day x 10 days
        assert excess_fuel_litres(18.0, 12.0, 8.0, 10) == 480.0

    def test_burning_under_oem_is_not_a_negative_saving(self):
        assert excess_fuel_litres(10.0, 12.0, 8.0, 10) == 0.0

    def test_fuel_cost_uses_diesel_price(self):
        assert fuel_cost_inr(100) == round(100 * DIESEL_PRICE_INR_PER_LITRE)

    def test_service_saving_nets_off_the_call_out(self):
        assert service_net_saving_inr(100) == fuel_cost_inr(100) - SERVICE_COST_INR

    def test_service_below_break_even_is_negative(self):
        assert service_net_saving_inr(1) < 0


class TestExcessIdleFuel:
    def test_only_the_excess_over_baseline_counts(self):
        # (5 - 3) excess h/day x 10 days x 20 L/h x idle fraction
        expected = round(2 * 10 * 20 * IDLE_FUEL_FRACTION, 1)
        assert excess_idle_litres(5.0, 3.0, 20.0, 10) == expected

    def test_idling_at_baseline_saves_nothing(self):
        assert excess_idle_litres(3.0, 3.0, 20.0, 10) == 0.0

    def test_idling_below_baseline_saves_nothing(self):
        assert excess_idle_litres(1.0, 3.0, 20.0, 10) == 0.0


class TestExpectedPenalty:
    def test_risk_weighted(self):
        expected = round(0.5 * 6 * 10000 * OVERDUE_PENALTY_MULTIPLIER)
        assert expected_penalty_inr(50.0, 6, 10000) == expected

    def test_zero_risk_zero_exposure(self):
        assert expected_penalty_inr(0.0, 6, 10000) == 0

    def test_risk_above_100_is_clamped(self):
        capped = expected_penalty_inr(150.0, 6, 10000)
        assert capped == expected_penalty_inr(100.0, 6, 10000)


class TestNoneSafety:
    """Nullable columns (gps_deviation_km, utilization on a fresh checkout) must not crash."""

    def test_none_inputs_return_zero_not_error(self):
        assert idle_cost_inr(None, None, None) == 0
        assert avoided_hire_inr(None, None) == 0
        assert excess_fuel_litres(None, None, None, None) == 0.0
        assert expected_penalty_inr(None, None, None) == 0
        assert idle_co2_kg(None, None) == 0.0
