"""The catalogue of planted defects.

Each defect is a realistic bug that is switched OFF in clean mode and ON in defects mode.
You can also switch them on one at a time:  python -m pipeline all --defects D03
"""

DEFECTS = {
    "D01": ("Duplicates loaded",
            "The in-batch de-duplication step is skipped, so a claim sent twice in the same file is loaded twice."),
    "D02": ("Orphan foreign keys",
            "Claims for unknown members or providers are loaded with a NULL key instead of being rejected."),
    "D03": ("Wrong code mapping",
            "Place-of-service code 23 (emergency room) is hard-coded to URGENT_CARE instead of EMERGENCY."),
    "D04": ("Date / timezone",
            "received_date is taken from the UTC timestamp, so claims received in the evening (US Eastern) shift to the next day."),
    "D05": ("Precision loss",
            "paid_amount goes through a float and is truncated to cents, so 19.99 becomes 19.98 for some values."),
    "D06": ("Late-arriving record dropped",
            "The incremental filter keeps only rows with updated_at newer than the high-water mark, so a claim that arrives late is silently skipped."),
    "D07": ("Schema drift not detected",
            "The source swaps two columns and adds a new one on day 4; the ETL reads columns by position and there is no schema contract check."),
    "D08": ("Non-idempotent re-run",
            "Staging and reject rows are appended instead of replacing the load_date partition, so a re-run doubles them."),
    "D09": ("SCD Type 2 with two current rows",
            "When a member changes plan the old row is not closed, so the member has two current rows."),
    "D10": ("Report fan-out",
            "The report looks up the member's current plan without the is_current filter, so a member with history is counted once per version."),
}


def parse(mode="clean", defects=None):
    """Return the set of active defect ids for a mode and an optional comma-separated override."""
    if defects:
        ids = {d.strip().upper() for d in str(defects).split(",") if d.strip()}
        unknown = ids - set(DEFECTS)
        if unknown:
            raise ValueError("Unknown defect id(s): %s. Known: %s" % (sorted(unknown), ", ".join(DEFECTS)))
        return ids
    if mode == "clean":
        return set()
    if mode == "defects":
        return set(DEFECTS)
    raise ValueError("mode must be 'clean' or 'defects', not %r" % mode)
