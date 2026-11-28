# Real results: clean mode vs defects mode

Produced by `python scripts/run_both_modes.py` on 2026-11-27 (Python 3.11.0, DuckDB 1.5.6, Windows-10-10.0.26300-SP0).

These are lab results from the synthetic data in this repo, not measurements of any real system.

| Path | Mode | Tests | Passed | Failed | Wall time |
|---|---|---|---|---|---|
| ETL | clean | 59 | 59 | 0 | 32 s |
| ETL | defects | 59 | 28 | 31 | 36 s |
| ELT | clean | 59 | 59 | 0 | 28 s |
| ELT | defects | 59 | 28 | 31 | 27 s |

## Performance check (clean mode)

| Path | Scale | Rows received | Pipeline time | Rows/s | Slowest single load | Budget |
|---|---|---|---|---|---|---|
| ETL | 10.0 | 104,406 | 5.8 s | 17,996 | 1.2 s | 120 s |
| ELT | 10.0 | 104,406 | 3.2 s | 32,545 | 0.4 s | 120 s |

## Failing tests, all defects on, ETL path

- `test_01_completeness::test_loaded_plus_rejected_equals_received`
- `test_01_completeness::test_no_staging_row_is_silently_dropped`
- `test_01_completeness::test_warehouse_holds_exactly_the_expected_claims`
- `test_01_completeness::test_reject_reasons_match_the_mapping_spec`
- `test_01_completeness::test_fact_row_count_equals_distinct_accepted_claims`
- `test_02_reconciliation::test_grand_total_paid_matches_the_source`
- `test_02_reconciliation::test_paid_by_provider_matches_the_source`
- `test_02_reconciliation::test_paid_by_provider_staging_vs_warehouse`
- `test_02_reconciliation::test_every_claim_amount_matches_to_the_cent`
- `test_03_uniqueness::test_claim_id_is_unique_in_fact_claims`
- `test_04_validity::test_fact_values_are_present_and_in_range`
- `test_05_referential_integrity::test_no_orphan_members_in_fact`
- `test_05_referential_integrity::test_no_orphan_providers_in_fact`
- `test_05_referential_integrity::test_unknown_members_and_providers_are_rejected_not_loaded`
- `test_06_transformation_rules::test_service_category_follows_the_reference_table`
- `test_06_transformation_rules::test_service_category_follows_the_mapping_spec`
- `test_06_transformation_rules::test_received_date_is_the_clients_local_date`
- `test_06_transformation_rules::test_member_plan_on_the_fact_is_the_plan_on_the_service_date`
- `test_07_incremental_cdc::test_adjusted_claims_hold_the_latest_version`
- `test_07_incremental_cdc::test_late_arriving_claims_are_loaded`
- `test_08_scd2::test_exactly_one_current_row_per_member`
- `test_08_scd2::test_versions_have_no_overlaps_or_gaps`
- `test_08_scd2::test_history_matches_the_member_snapshots`
- `test_08_scd2::test_current_row_matches_the_latest_snapshot`
- `test_08_scd2::test_history_rows_are_closed_the_day_before_the_change`
- `test_09_idempotency::test_rerun_of_the_last_load_changes_nothing[stg_claims]`
- `test_10_schema_drift::test_every_source_file_matches_the_feed_contract`
- `test_10_schema_drift::test_the_pipeline_checked_and_accepted_every_file_schema`
- `test_11_report_reconciliation::test_report_matches_the_warehouse_by_provider_and_month`
- `test_11_report_reconciliation::test_report_grand_total_matches_the_source`
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan`

## Failing tests, all defects on, ELT path

- `test_01_completeness::test_loaded_plus_rejected_equals_received`
- `test_01_completeness::test_no_staging_row_is_silently_dropped`
- `test_01_completeness::test_warehouse_holds_exactly_the_expected_claims`
- `test_01_completeness::test_reject_reasons_match_the_mapping_spec`
- `test_01_completeness::test_fact_row_count_equals_distinct_accepted_claims`
- `test_02_reconciliation::test_grand_total_paid_matches_the_source`
- `test_02_reconciliation::test_paid_by_provider_matches_the_source`
- `test_02_reconciliation::test_paid_by_provider_staging_vs_warehouse`
- `test_02_reconciliation::test_every_claim_amount_matches_to_the_cent`
- `test_03_uniqueness::test_claim_id_is_unique_in_fact_claims`
- `test_04_validity::test_fact_values_are_present_and_in_range`
- `test_05_referential_integrity::test_no_orphan_members_in_fact`
- `test_05_referential_integrity::test_no_orphan_providers_in_fact`
- `test_05_referential_integrity::test_unknown_members_and_providers_are_rejected_not_loaded`
- `test_06_transformation_rules::test_service_category_follows_the_reference_table`
- `test_06_transformation_rules::test_service_category_follows_the_mapping_spec`
- `test_06_transformation_rules::test_received_date_is_the_clients_local_date`
- `test_06_transformation_rules::test_member_plan_on_the_fact_is_the_plan_on_the_service_date`
- `test_07_incremental_cdc::test_adjusted_claims_hold_the_latest_version`
- `test_07_incremental_cdc::test_late_arriving_claims_are_loaded`
- `test_08_scd2::test_exactly_one_current_row_per_member`
- `test_08_scd2::test_versions_have_no_overlaps_or_gaps`
- `test_08_scd2::test_history_matches_the_member_snapshots`
- `test_08_scd2::test_current_row_matches_the_latest_snapshot`
- `test_08_scd2::test_history_rows_are_closed_the_day_before_the_change`
- `test_09_idempotency::test_rerun_of_the_last_load_changes_nothing[stg_claims]`
- `test_10_schema_drift::test_every_source_file_matches_the_feed_contract`
- `test_10_schema_drift::test_the_pipeline_checked_and_accepted_every_file_schema`
- `test_11_report_reconciliation::test_report_matches_the_warehouse_by_provider_and_month`
- `test_11_report_reconciliation::test_report_grand_total_matches_the_source`
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan`
