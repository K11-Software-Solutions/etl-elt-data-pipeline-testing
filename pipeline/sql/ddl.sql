-- Warehouse tables. Like Amazon Redshift, nothing here declares PRIMARY KEY or UNIQUE:
-- Redshift accepts those constraints but does not enforce them, so duplicates are possible
-- and uniqueness must be TESTED, not assumed.

-- Bronze: the file exactly as received, every column as text (ELT path only).
CREATE TABLE IF NOT EXISTS raw_claims (
    claim_id VARCHAR, member_id VARCHAR, provider_id VARCHAR, service_date VARCHAR,
    place_of_service VARCHAR, paid_amount VARCHAR, received_at VARCHAR, updated_at VARCHAR,
    load_date DATE, source_file VARCHAR, source_row INTEGER
);

-- Silver (staging): every received row, typed. Values that cannot be typed become NULL.
CREATE TABLE IF NOT EXISTS stg_claims (
    claim_id VARCHAR, member_id VARCHAR, provider_id VARCHAR, service_date DATE,
    place_of_service VARCHAR, paid_amount DECIMAL(12, 2), received_at VARCHAR, updated_at TIMESTAMP,
    load_date DATE, source_file VARCHAR, source_row INTEGER
);

-- Rows that failed a rule, with the reason. loaded + rejected must equal received.
CREATE TABLE IF NOT EXISTS claims_rejects (
    claim_id VARCHAR, load_date DATE, reject_reason VARCHAR, source_file VARCHAR, source_row INTEGER
);

-- Gold (warehouse model).
CREATE TABLE IF NOT EXISTS dim_member (
    member_key BIGINT, member_id VARCHAR, plan_code VARCHAR, state VARCHAR,
    valid_from DATE, valid_to DATE, is_current BOOLEAN          -- SCD Type 2
);
CREATE TABLE IF NOT EXISTS dim_provider (
    provider_key BIGINT, provider_id VARCHAR, provider_name VARCHAR, specialty VARCHAR
);
CREATE TABLE IF NOT EXISTS ref_place_of_service (
    pos_code VARCHAR, service_category VARCHAR, description VARCHAR
);
CREATE TABLE IF NOT EXISTS fact_claims (
    claim_key BIGINT, claim_id VARCHAR, member_key BIGINT, provider_key BIGINT,
    service_date DATE, place_of_service VARCHAR, service_category VARCHAR,
    paid_amount DECIMAL(12, 2), received_date DATE, updated_at TIMESTAMP, load_date DATE
);

-- Operational tables.
CREATE TABLE IF NOT EXISTS load_audit (
    run_id VARCHAR, pipeline_path VARCHAR, load_date DATE, source_file VARCHAR, schema_status VARCHAR,
    received_count INTEGER, loaded_count INTEGER, rejected_count INTEGER,
    started_at TIMESTAMP, finished_at TIMESTAMP, duration_s DOUBLE
);
CREATE TABLE IF NOT EXISTS etl_watermark (
    pipeline VARCHAR, hwm_partition DATE, hwm_updated_at TIMESTAMP, updated_at TIMESTAMP
);
