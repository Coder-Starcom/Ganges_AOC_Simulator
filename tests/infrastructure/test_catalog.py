import copy
import json
from pathlib import Path

import pytest

from simulation.infrastructure.facilities import (
    DEFAULT_CATALOG_PATH,
    CapacityKind,
    FacilityCatalog,
    FacilityType,
    FacilityTypeSpec,
    InfrastructureError,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def catalog_dict() -> dict:
    return json.loads(DEFAULT_CATALOG_PATH.read_text(encoding="utf-8"))


def test_shipped_catalog_defines_every_facility_type(catalog):
    assert catalog.currency == "INR"
    assert set(catalog.facility_types) == set(FacilityType)

    check_in = catalog.spec(FacilityType.CHECK_IN_COUNTER)
    security = catalog.spec(FacilityType.SECURITY_LANE)
    gate = catalog.spec(FacilityType.GATE)
    waiting = catalog.spec(FacilityType.WAITING_AREA)

    assert check_in.capacity_kind is CapacityKind.THROUGHPUT
    assert check_in.capacity_unit == "passengers_per_hour"
    assert security.capacity_kind is CapacityKind.THROUGHPUT
    assert gate.capacity_kind is CapacityKind.CONCURRENT
    assert gate.capacity_unit == "aircraft_stands"
    assert waiting.capacity_kind is CapacityKind.STORAGE
    assert waiting.capacity_unit == "persons"
    # The three capacity kinds are deliberately not interchangeable.
    assert check_in.capacity_unit != waiting.capacity_unit
    assert waiting.prerequisite is FacilityType.SECURITY_LANE


def test_all_catalog_costs_and_limits_are_coherent(catalog):
    for facility_type in FacilityType:
        spec = catalog.spec(facility_type)
        assert spec.capacity_per_unit > 0
        assert spec.construction_cost_per_unit > 0
        assert spec.operating_cost_per_hour_per_unit >= 0
        assert spec.max_units >= 1
        assert spec.max_capacity_per_unit >= spec.capacity_per_unit


def test_catalog_roundtrip_preserves_every_spec(catalog):
    restored = FacilityCatalog.from_dict(catalog.to_dict())
    assert restored == catalog
    assert restored.to_dict() == catalog.to_dict()


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.pop("currency"), "missing catalogue key"),
        (lambda d: d.update({"unexpected": 1}), "unknown catalogue keys"),
        (lambda d: d["facility_types"].pop("gate"), "missing facility types"),
        (
            lambda d: d["facility_types"].update({"hangar": d["facility_types"]["gate"]}),
            "unknown facility type",
        ),
        (
            lambda d: d["facility_types"]["gate"].update({"capacity_per_unit": 0}),
            "capacity_per_unit",
        ),
        (
            lambda d: d["facility_types"]["gate"].update({"construction_cost_per_unit": -1}),
            "construction_cost_per_unit",
        ),
        (
            lambda d: d["facility_types"]["gate"].update({"operating_cost_per_hour_per_unit": -5}),
            "operating_cost_per_hour_per_unit",
        ),
        (
            lambda d: d["facility_types"]["gate"].update({"capacity_kind": "magic"}),
            "unknown capacity_kind",
        ),
        (
            lambda d: d["facility_types"]["gate"].update({"max_units": 0}),
            "max_units",
        ),
        (
            lambda d: d["facility_types"]["gate"].update(
                {"upgrade_supported": True, "upgrade_capacity_step": 0}
            ),
            "upgrade_capacity_step",
        ),
        (
            lambda d: d["facility_types"]["check_in_counter"].update(
                {"max_capacity_per_unit": 30}
            ),
            "max_capacity_per_unit",
        ),
        (
            lambda d: d["facility_types"]["waiting_area"].update(
                {"prerequisite": "waiting_area"}
            ),
            "cannot require itself",
        ),
        (
            lambda d: d["facility_types"]["waiting_area"].update({"prerequisite": "hangar"}),
            "unknown prerequisite",
        ),
        (
            lambda d: d["facility_types"]["gate"].update({"extra_setting": 1}),
            "unknown keys for facility",
        ),
    ],
)
def test_invalid_catalogues_are_rejected(mutate, message):
    data = catalog_dict()
    mutate(data)
    with pytest.raises(InfrastructureError) as excinfo:
        FacilityCatalog.from_dict(data)
    assert message in str(excinfo.value)


def test_unsupported_upgrade_must_not_cost_or_add_capacity():
    with pytest.raises(InfrastructureError):
        FacilityTypeSpec(
            facility_type=FacilityType.GATE,
            display_name="Gate",
            description="stand",
            capacity_kind=CapacityKind.CONCURRENT,
            capacity_unit="aircraft_stands",
            capacity_per_unit=1,
            construction_cost_per_unit=100,
            operating_cost_per_hour_per_unit=1,
            max_units=2,
            upgrade_supported=False,
            upgrade_capacity_step=0,
            max_capacity_per_unit=2,
            upgrade_cost=1,
        )


def test_missing_catalog_file_is_reported(tmp_path):
    with pytest.raises(InfrastructureError):
        FacilityCatalog.load(tmp_path / "missing.json")


def test_catalog_override_is_loaded_from_json(catalog):
    data = copy.deepcopy(catalog.to_dict())
    data["facility_types"]["gate"]["display_name"] = "Renamed gate"
    restored = FacilityCatalog.from_dict(data)
    assert restored.spec(FacilityType.GATE).display_name == "Renamed gate"
