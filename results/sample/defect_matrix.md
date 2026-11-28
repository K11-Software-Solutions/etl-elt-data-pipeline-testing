# Defect matrix: which tests catch which defect

Each row is one test run with **only that defect switched on** (`pytest --defects Dxx -m "not performance"`).
Run on 2026-11-27. Every defect is caught by at least one test on both paths.

| Defect | What it is | ETL: tests failed | ELT: tests failed |
|---|---|---|---|
| D01 | Duplicates loaded | 9 | 9 |
| D02 | Orphan foreign keys | 11 | 11 |
| D03 | Wrong code mapping | 2 | 2 |
| D04 | Date / timezone | 1 | 1 |
| D05 | Precision loss | 7 | 7 |
| D06 | Late-arriving record dropped | 11 | 11 |
| D07 | Schema drift not detected | 12 | 2 |
| D08 | Non-idempotent re-run | 2 | 2 |
| D09 | SCD Type 2 with two current rows | 9 | 17 |
| D10 | Report fan-out | 3 | 3 |

## D01 · Duplicates loaded

The in-batch de-duplication step is skipped, so a claim sent twice in the same file is loaded twice.

- `test_01_completeness::test_fact_row_count_equals_distinct_accepted_claims` (both)
- `test_01_completeness::test_reject_reasons_match_the_mapping_spec` (both)
- `test_02_reconciliation::test_grand_total_paid_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_staging_vs_warehouse` (both)
- `test_03_uniqueness::test_claim_id_is_unique_in_fact_claims` (both)
- `test_09_idempotency::test_rerun_of_the_last_load_changes_nothing[fact_claims]` (both)
- `test_11_report_reconciliation::test_report_grand_total_matches_the_source` (both)
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan` (both)

## D02 · Orphan foreign keys

Claims for unknown members or providers are loaded with a NULL key instead of being rejected.

- `test_01_completeness::test_fact_row_count_equals_distinct_accepted_claims` (both)
- `test_01_completeness::test_reject_reasons_match_the_mapping_spec` (both)
- `test_01_completeness::test_warehouse_holds_exactly_the_expected_claims` (both)
- `test_02_reconciliation::test_grand_total_paid_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_staging_vs_warehouse` (both)
- `test_04_validity::test_fact_values_are_present_and_in_range` (both)
- `test_05_referential_integrity::test_no_orphan_members_in_fact` (both)
- `test_05_referential_integrity::test_no_orphan_providers_in_fact` (both)
- `test_05_referential_integrity::test_unknown_members_and_providers_are_rejected_not_loaded` (both)
- `test_11_report_reconciliation::test_report_matches_the_warehouse_by_provider_and_month` (both)

## D03 · Wrong code mapping

Place-of-service code 23 (emergency room) is hard-coded to URGENT_CARE instead of EMERGENCY.

- `test_06_transformation_rules::test_service_category_follows_the_mapping_spec` (both)
- `test_06_transformation_rules::test_service_category_follows_the_reference_table` (both)

## D04 · Date / timezone

received_date is taken from the UTC timestamp, so claims received in the evening (US Eastern) shift to the next day.

- `test_06_transformation_rules::test_received_date_is_the_clients_local_date` (both)

## D05 · Precision loss

paid_amount goes through a float and is truncated to cents, so 19.99 becomes 19.98 for some values.

- `test_02_reconciliation::test_every_claim_amount_matches_to_the_cent` (both)
- `test_02_reconciliation::test_grand_total_paid_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_staging_vs_warehouse` (both)
- `test_07_incremental_cdc::test_adjusted_claims_hold_the_latest_version` (both)
- `test_11_report_reconciliation::test_report_grand_total_matches_the_source` (both)
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan` (both)

## D06 · Late-arriving record dropped

The incremental filter keeps only rows with updated_at newer than the high-water mark, so a claim that arrives late is silently skipped.

- `test_01_completeness::test_fact_row_count_equals_distinct_accepted_claims` (both)
- `test_01_completeness::test_loaded_plus_rejected_equals_received` (both)
- `test_01_completeness::test_no_staging_row_is_silently_dropped` (both)
- `test_01_completeness::test_warehouse_holds_exactly_the_expected_claims` (both)
- `test_02_reconciliation::test_grand_total_paid_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_matches_the_source` (both)
- `test_02_reconciliation::test_paid_by_provider_staging_vs_warehouse` (both)
- `test_07_incremental_cdc::test_late_arriving_claims_are_loaded` (both)
- `test_09_idempotency::test_rerun_of_the_last_load_changes_nothing[claims_rejects]` (both)
- `test_11_report_reconciliation::test_report_grand_total_matches_the_source` (both)
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan` (both)

## D07 · Schema drift not detected

The source swaps two columns and adds a new one on day 4; the ETL reads columns by position and there is no schema contract check.

- `test_01_completeness::test_fact_row_count_equals_distinct_accepted_claims` (ETL only)
- `test_01_completeness::test_reject_reasons_match_the_mapping_spec` (ETL only)
- `test_01_completeness::test_warehouse_holds_exactly_the_expected_claims` (ETL only)
- `test_02_reconciliation::test_every_claim_amount_matches_to_the_cent` (ETL only)
- `test_02_reconciliation::test_grand_total_paid_matches_the_source` (ETL only)
- `test_02_reconciliation::test_paid_by_provider_matches_the_source` (ETL only)
- `test_07_incremental_cdc::test_adjusted_claims_hold_the_latest_version` (ETL only)
- `test_07_incremental_cdc::test_late_arriving_claims_are_loaded` (ETL only)
- `test_10_schema_drift::test_every_source_file_matches_the_feed_contract` (both)
- `test_10_schema_drift::test_the_pipeline_checked_and_accepted_every_file_schema` (both)
- `test_11_report_reconciliation::test_report_grand_total_matches_the_source` (ETL only)
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan` (ETL only)

## D08 · Non-idempotent re-run

Staging and reject rows are appended instead of replacing the load_date partition, so a re-run doubles them.

- `test_09_idempotency::test_rerun_of_the_last_load_changes_nothing[claims_rejects]` (both)
- `test_09_idempotency::test_rerun_of_the_last_load_changes_nothing[stg_claims]` (both)

## D09 · SCD Type 2 with two current rows

When a member changes plan the old row is not closed, so the member has two current rows.

- `test_01_completeness::test_fact_row_count_equals_distinct_accepted_claims` (ELT only)
- `test_01_completeness::test_loaded_plus_rejected_equals_received` (ELT only)
- `test_01_completeness::test_reject_reasons_match_the_mapping_spec` (ELT only)
- `test_02_reconciliation::test_grand_total_paid_matches_the_source` (ELT only)
- `test_02_reconciliation::test_paid_by_provider_matches_the_source` (ELT only)
- `test_02_reconciliation::test_paid_by_provider_staging_vs_warehouse` (ELT only)
- `test_03_uniqueness::test_claim_id_is_unique_in_fact_claims` (ELT only)
- `test_06_transformation_rules::test_member_plan_on_the_fact_is_the_plan_on_the_service_date` (both)
- `test_08_scd2::test_current_row_matches_the_latest_snapshot` (both)
- `test_08_scd2::test_exactly_one_current_row_per_member` (both)
- `test_08_scd2::test_history_matches_the_member_snapshots` (both)
- `test_08_scd2::test_history_rows_are_closed_the_day_before_the_change` (both)
- `test_08_scd2::test_versions_have_no_overlaps_or_gaps` (both)
- `test_09_idempotency::test_rerun_of_the_last_load_changes_nothing[fact_claims]` (ELT only)
- `test_11_report_reconciliation::test_report_grand_total_matches_the_source` (both)
- `test_11_report_reconciliation::test_report_matches_the_warehouse_by_provider_and_month` (both)
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan` (both)

## D10 · Report fan-out

The report looks up the member's current plan without the is_current filter, so a member with history is counted once per version.

- `test_11_report_reconciliation::test_report_grand_total_matches_the_source` (both)
- `test_11_report_reconciliation::test_report_matches_the_warehouse_by_provider_and_month` (both)
- `test_11_report_reconciliation::test_report_uses_each_members_current_plan` (both)
