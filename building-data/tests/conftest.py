"""Portable guards for tests bound to gitignored production artifacts.

The guarded tests remain collected and run automatically whenever their exact
production inputs are present.  A fresh clone cannot reconstruct those inputs:
they are intentionally outside Git, so absence is an environment skip rather
than a product failure.
"""

from __future__ import annotations

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
V22_DB = ROOT / "data" / "curated" / "divisare_metadata_v2_2.db"
ENRICHMENT = ROOT / "data" / "enrichment"
REPORTS = ROOT / "data" / "reports"
N100_DB = ENRICHMENT / "vnext_identity_n100_v1.db"
N100_CHAIN = (
    N100_DB,
    REPORTS / "vnext_identity_n100_v1_manifest.json",
    REPORTS / "vnext_identity_n100_v1_adjudication_locked.json",
)
CANDIDATES_V2_DB = ENRICHMENT / "vnext_identity_candidates_v2.db"
PROBE_V1_DB = ENRICHMENT / "vnext_identity_instrument_probe_v1.db"
PROBE_V2_DB = ENRICHMENT / "vnext_identity_instrument_probe_v2.db"
V2_PROBE_DB = ENRICHMENT / "vnext_identity_instrument_v2_probe_v1.db"
PROBE_V1_INPUTS = (
    PROBE_V1_DB,
    REPORTS / "vnext_identity_instrument_probe_v1_report.json",
    REPORTS / "vnext_identity_instrument_probe_v1_manifest.json",
    REPORTS / "vnext_identity_instrument_probe_v1_sample_manifest.json",
    REPORTS / "vnext_identity_instrument_probe_v1_fetch_manifest.json",
    REPORTS / "vnext_identity_instrument_probe_v1_fetch_cap_correction.json",
    REPORTS / "vnext_identity_instrument_probe_v1_adjudication_locked.json",
)
V21_PROBE_INPUTS = (
    N100_DB,
    V2_PROBE_DB,
    REPORTS / "vnext_identity_instrument_v2_probe_v1_report.json",
    REPORTS / "vnext_identity_instrument_v2_probe_v1_manifest.json",
    REPORTS / "vnext_identity_instrument_v2_probe_v1_final_validation_v4.json",
)
V21_REPAIR_INPUTS = (
    N100_DB,
    PROBE_V1_DB,
    PROBE_V2_DB,
    V2_PROBE_DB,
    REPORTS / "vnext_identity_instrument_probe_v2_sample_manifest.json",
    REPORTS / "vnext_identity_instrument_probe_v2_fetch_manifest.json",
    REPORTS / "vnext_identity_instrument_probe_v2_fetch_report.json",
)


_REQUIREMENTS: dict[tuple[str, str], tuple[Path, ...]] = {
    (
        "test_divisare_d2_decisions_v23.py",
        "test_component_union_cannot_collapse_a_reject_or_defer",
    ): (V22_DB,),
    (
        "test_divisare_d2_decisions_v23.py",
        "test_exact_parent_pending_pair_snapshot_and_counts",
    ): (V22_DB,),
    (
        "test_divisare_reviewed_v23.py",
        "test_production_validate_only_has_no_output_side_effect",
    ): (V22_DB,),
    (
        "test_vnext_identity_instrument_v21_probe.py",
        "test_stage_a_b_exact_210_105_102_replay_and_immutable_rows",
    ): (N100_DB,),
    (
        "test_vnext_identity_instrument_v21_probe.py",
        "test_full_temp_workflow_blindness_state_gate_and_recovery",
    ): V21_PROBE_INPUTS,
    (
        "test_vnext_identity_instrument_v21_probe.py",
        "test_quota_at_or_below_twenty_is_sticky",
    ): V21_PROBE_INPUTS,
    (
        "test_vnext_identity_instrument_v21_probe_validator.py",
        "test_real_n100_replay_is_102_of_105_with_three_frozen_mismatches",
    ): (N100_DB,),
    (
        "test_vnext_identity_wp24.py",
        "test_regression_gold_derives_exact_33_frozen_cases_without_drafts",
    ): N100_CHAIN,
    (
        "test_vnext_identity_instrument_v21_probe_repair_validator.py",
        "test_real_repair_source_is_exact_failed_17_only",
    ): (PROBE_V1_DB, PROBE_V2_DB),
    (
        "test_vnext_identity_instrument_v21_probe_repair_validator.py",
        "test_source_delta_tamper_is_rejected",
    ): (PROBE_V1_DB, PROBE_V2_DB),
    (
        "test_vnext_identity_instrument_v21_probe_repair_validator.py",
        "test_source_delta_rejects_success_change_and_failed_identity_change",
    ): (PROBE_V1_DB, PROBE_V2_DB),
    (
        "test_vnext_identity_instrument_v21_probe_repair.py",
        "test_initialize_is_recoverable_after_criteria_freeze",
    ): V21_REPAIR_INPUTS,
    (
        "test_vnext_identity_instrument_v2_probe_validator.py",
        "test_wp26_authoritative_48_row_packet_binding_sha",
    ): PROBE_V1_INPUTS,
    (
        "test_vnext_identity_instrument_v2_probe_validator.py",
        "test_wp26_visual_inventory_sha_and_total_bytes",
    ): PROBE_V1_INPUTS,
    (
        "test_vnext_identity_wp22.py",
        "test_v2_artifact_pin_is_immutable",
    ): (CANDIDATES_V2_DB,),
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip only production-bound tests whose exact ignored inputs are absent."""

    for item in items:
        test_name = getattr(item, "originalname", None) or item.name
        required = _REQUIREMENTS.get((Path(str(item.fspath)).name, test_name))
        if required is None:
            continue
        missing = tuple(path for path in required if not path.is_file())
        if missing:
            relative = ", ".join(str(path.relative_to(ROOT)) for path in missing)
            item.add_marker(
                pytest.mark.skip(
                    reason=(
                        "requires exact gitignored production artifact(s), "
                        f"kept on the office PC: {relative}"
                    )
                )
            )
