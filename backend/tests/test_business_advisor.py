"""Behavioural tests for the Business Advisor engine."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from conftest import make_equipment, make_rental, make_site  # noqa: E402
from ml.business_advisor import (  # noqa: E402
    RECOMMENDATION_TYPES,
    advise,
    build_context,
    generate_investigate_deviation,
    generate_recall_idle,
    generate_service_inefficient_unit,
    summarise,
)


def types_in(recommendations):
    return {r["type"] for r in recommendations}


class TestBalancedFleetStaysSilent:
    """The most important test here: an advisor that always finds something measures nothing."""

    def test_no_recommendations_on_a_balanced_fleet(self, balanced_fleet):
        recs, ctx = advise(*balanced_fleet)
        assert ctx is not None
        assert recs == []

    def test_summary_is_all_zeros(self, balanced_fleet):
        recs, _ = advise(*balanced_fleet)
        totals = summarise(recs)
        assert totals["netSavingsInr"] == 0
        assert totals["recommendationCount"] == 0


class TestWindowAnchoring:
    def test_as_of_comes_from_the_data_not_the_clock(self, balanced_fleet):
        _, ctx = advise(*balanced_fleet)
        # Fixtures are anchored to 2025, long before any plausible wall clock.
        assert ctx.as_of.year == 2025

    def test_thin_data_widens_the_window_and_says_so(self, thin_fleet):
        _, ctx = advise(*thin_fleet)
        assert ctx.widened is True
        assert ctx.widened_steps > 0

    def test_ample_data_does_not_widen(self, balanced_fleet):
        _, ctx = advise(*balanced_fleet)
        assert ctx.widened is False
        assert ctx.window_days == 90


class TestTransfer:
    def test_fires_when_a_close_donor_and_hot_receiver_exist(self, imbalanced_fleet):
        recs, _ = advise(*imbalanced_fleet)
        assert "rebalance_transfer" in types_in(recs)

    def test_transfer_points_from_the_cold_site_to_the_hot_one(self, imbalanced_fleet):
        recs, _ = advise(*imbalanced_fleet)
        transfer = next(r for r in recs if r["type"] == "rebalance_transfer")
        assert transfer["action"]["fromSiteId"] == "S002"
        assert transfer["action"]["toSiteId"] == "S001"

    def test_distance_kills_the_transfer(self, distant_fleet):
        """A 2,000 km haul must not be recommended just because the utilization gap is real."""
        recs, _ = advise(*distant_fleet)
        assert "rebalance_transfer" not in types_in(recs)

    def test_a_hot_site_is_never_left_without_advice(self, distant_fleet):
        recs, _ = advise(*distant_fleet)
        assert recs, "an unservable hot site should still produce some recommendation"


class TestRecallIdle:
    def test_fires_for_a_chronically_idle_active_rental(self):
        rentals, equipment = [], []
        for m in range(45):
            eid = f"EQ{m:02d}"
            rentals.append(make_rental(f"r{m}", eid, "S001", checkout_offset=10 + (m % 60)))
            equipment.append(make_equipment(eid, status="rented"))
        rentals.append(make_rental(
            "idle1", "EQIDLE", "S001",
            utilization=2.0, engine=0.2, idle=10.4,
            status="rented", days=40, checkout_offset=5, rate=10500,
        ))
        equipment.append(make_equipment("EQIDLE", status="rented"))
        sites = [make_site("S001", 12.97, 77.59)]

        recs, _ = advise(rentals, equipment, sites)
        recall = [r for r in recs if r["type"] == "recall_idle"]
        assert recall, "a rental at 2% utilization should be recalled"
        assert recall[0]["action"]["equipmentId"] == "EQIDLE"

    def test_silent_on_balanced_fleet(self, balanced_fleet):
        ctx = build_context(*balanced_fleet)
        assert generate_recall_idle(ctx, set()) == []


class TestServiceInefficientUnit:
    def test_flags_burn_far_above_oem(self):
        rentals, equipment = [], []
        for m in range(45):
            eid = f"EQ{m:02d}"
            rentals.append(make_rental(f"r{m}", eid, "S001", checkout_offset=10 + (m % 60)))
            equipment.append(make_equipment(eid, status="rented"))
        rentals.append(make_rental(
            "thirsty", "EQTHIRST", "S001",
            fuel_ratio=2.5, fuel_rate=30.0, oem_rate=12.0, engine=11.0, days=30,
        ))
        equipment.append(make_equipment("EQTHIRST", status="rented"))

        recs, _ = advise(rentals, equipment, [make_site("S001", 12.97, 77.59)])
        service = [r for r in recs if r["type"] == "service_inefficient_unit"]
        assert service
        assert service[0]["action"]["equipmentId"] == "EQTHIRST"

    def test_silent_when_every_machine_is_near_oem(self, balanced_fleet):
        ctx = build_context(*balanced_fleet)
        assert generate_service_inefficient_unit(ctx) == []


class TestInvestigateDeviation:
    def test_null_deviation_is_absent_not_zero(self, balanced_fleet):
        """Ghost machines have no assigned site — they must not be reported as '0 km off site'."""
        rentals, equipment, sites = balanced_fleet
        rentals.append(make_rental(
            "ghost", "EQGHOST", None, status="rented",
            gps_deviation=None, operator_id=None,
        ))
        equipment.append(make_equipment("EQGHOST", status="rented"))

        ctx = build_context(rentals, equipment, sites)
        assert generate_investigate_deviation(ctx) == []

    def test_fires_on_a_large_deviation(self, balanced_fleet):
        rentals, equipment, sites = balanced_fleet
        rentals.append(make_rental(
            "stray", "EQSTRAY", "S000", status="rented",
            gps_deviation=468.0, days=30, checkout_offset=5,
        ))
        equipment.append(make_equipment("EQSTRAY", status="rented"))

        ctx = build_context(rentals, equipment, sites)
        found = generate_investigate_deviation(ctx)
        assert found and found[0]["action"]["equipmentId"] == "EQSTRAY"

    def test_confidence_is_capped_because_it_is_a_signal_not_a_loss(self, balanced_fleet):
        rentals, equipment, sites = balanced_fleet
        rentals.append(make_rental(
            "stray", "EQSTRAY", "S000", status="rented",
            gps_deviation=468.0, days=30, checkout_offset=5,
        ))
        equipment.append(make_equipment("EQSTRAY", status="rented"))

        recs, _ = advise(rentals, equipment, sites)
        stray = next(r for r in recs if r["type"] == "investigate_deviation")
        assert stray["confidence"] <= 0.4


class TestContractInvariants:
    """Rules from the recommendation contract that must hold for every family."""

    @pytest.fixture
    def all_recs(self, imbalanced_fleet):
        recs, _ = advise(*imbalanced_fleet)
        assert recs
        return recs

    def test_breakdown_sums_to_net(self, all_recs):
        for r in all_recs:
            total = sum(item["amountInr"] for item in r["impact"]["savingsBreakdown"])
            assert total == r["impact"]["netSavingsInr"], r["id"]

    def test_no_zero_or_negative_recommendations(self, all_recs):
        for r in all_recs:
            assert r["impact"]["netSavingsInr"] > 0, r["id"]

    def test_evidence_always_cites_rentals(self, all_recs):
        for r in all_recs:
            assert r["evidence"]["rentalIds"], r["id"]

    def test_scoring_internals_do_not_leak(self, all_recs):
        for r in all_recs:
            assert "_meta" not in r

    def test_ids_are_unique(self, all_recs):
        ids = [r["id"] for r in all_recs]
        assert len(ids) == len(set(ids))

    def test_known_type_and_priority(self, all_recs):
        for r in all_recs:
            assert r["type"] in RECOMMENDATION_TYPES
            assert r["priority"] in ("high", "medium", "low")

    def test_every_number_quoted_in_reason_appears_in_evidence(self, all_recs):
        """Explainability: prose may not assert a figure the evidence does not carry."""
        for r in all_recs:
            evidence_numbers = {
                str(m["value"]) for m in r["evidence"]["metrics"]
            } | {
                f"{float(m['value']):g}" for m in r["evidence"]["metrics"]
                if isinstance(m["value"], (int, float))
            }
            # Percentages are the figures most likely to be paraphrased rather than sourced.
            for token in re.findall(r"(\d+\.\d+)%", r["reason"]):
                assert token in evidence_numbers or f"{float(token):g}" in evidence_numbers, (
                    f"{r['id']} quotes {token}% in its reason but no metric carries it"
                )


class TestDeterminism:
    def test_two_identical_runs_agree(self, imbalanced_fleet):
        first, _ = advise(*imbalanced_fleet)
        second, _ = advise(*imbalanced_fleet)
        assert [r["id"] for r in first] == [r["id"] for r in second]
        assert [r["score"] for r in first] == [r["score"] for r in second]

    def test_ranking_is_descending_by_score(self, imbalanced_fleet):
        recs, _ = advise(*imbalanced_fleet)
        scores = [r["score"] for r in recs]
        assert scores == sorted(scores, reverse=True)


class TestDeduplication:
    def test_one_action_per_machine(self):
        """A machine that is idle, astray and inefficient should yield one action, not three."""
        rentals, equipment = [], []
        for m in range(45):
            eid = f"EQ{m:02d}"
            rentals.append(make_rental(f"r{m}", eid, "S001", checkout_offset=10 + (m % 60)))
            equipment.append(make_equipment(eid, status="rented"))
        rentals.append(make_rental(
            "multi", "EQMULTI", "S001",
            utilization=2.0, engine=0.2, idle=10.4, status="rented",
            days=40, checkout_offset=5, rate=12000,
            fuel_ratio=2.6, fuel_rate=32.0, oem_rate=12.0, gps_deviation=300.0,
        ))
        equipment.append(make_equipment("EQMULTI", status="rented"))

        recs, _ = advise(rentals, equipment, [make_site("S001", 12.97, 77.59)])
        for_machine = [r for r in recs if r["action"].get("equipmentId") == "EQMULTI"]
        assert len(for_machine) == 1
        assert for_machine[0]["alsoFlagged"], "suppressed signals must stay visible"


class TestEmptyInput:
    def test_no_rentals_returns_no_context(self):
        recs, ctx = advise([], [], [])
        assert recs == []
        assert ctx is None
