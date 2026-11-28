"""Synthetic data generator: writes the 'lake' that the pipeline reads.

Everything is made up. There is no real PHI: member, provider and claim ids are sequence numbers,
there are no names, dates of birth, addresses or diagnosis codes. The same seed always gives the
same files, so test results are repeatable.

Layout (S3-style partitions):
    lake/claims/client=acme/2026/11/03/claims_20261103.csv   one claims file per day
    lake/members/2026/11/03/members_20261103.csv             full member snapshot per day
    lake/providers/providers.csv                              provider reference file
    lake/reference/place_of_service_map.csv                   code mapping (copied from contracts/)

Each claims file deliberately contains rows a correct pipeline must handle:
invalid rows (rejected with a reason), exact duplicates, adjusted claims (CDC updates) and,
on day 4, claims that arrive late. Only defect D07 changes the data itself (schema drift).
"""
import csv
import datetime as dt
import json
import os
import random
import shutil
from decimal import Decimal

from . import config

CLIENT = "acme"
PLANS = ["HMO-GOLD", "HMO-SILVER", "PPO-GOLD", "PPO-SILVER", "EPO-BRONZE"]
STATES = ["IL", "WI", "IN", "MI", "OH"]
SPECIALTIES = ["Family Medicine", "Cardiology", "Orthopedics", "Pediatrics", "Radiology", "Emergency Medicine"]
POS_WEIGHTS = [("11", 45), ("02", 10), ("22", 10), ("19", 5), ("20", 8), ("23", 10), ("21", 5), ("81", 7)]
LOCAL_OFFSET = dt.timezone(dt.timedelta(hours=-5))  # US Eastern Standard Time (DST ended 1 Nov 2026)
FEED_COLUMNS = ["claim_id", "member_id", "provider_id", "service_date", "place_of_service",
                "paid_amount", "received_at", "updated_at"]
DRIFT_COLUMNS = ["claim_id", "member_id", "provider_id", "service_date", "paid_amount",
                 "place_of_service", "received_at", "updated_at", "claim_status"]


def _amount(rng):
    # Cents from 0.00 to 4,999.99. Many of these values are not exact in binary floating point,
    # which is what makes the precision defect (D05) visible.
    return Decimal(rng.randint(0, 499999)) / 100


def _pos(rng):
    codes, weights = zip(*POS_WEIGHTS)
    return rng.choices(codes, weights=weights)[0]


def _local_ts(rng, day):
    seconds = rng.randint(7 * 3600, 24 * 3600 - 1)  # 07:00:00 to 23:59:59 local time
    return dt.datetime.combine(day, dt.time()) .replace(tzinfo=LOCAL_OFFSET) + dt.timedelta(seconds=seconds)


def _utc_text(ts):
    return ts.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def generate(workdir, scale=1.0, days=config.DAYS, defects=frozenset(), seed=11):
    rng = random.Random(seed)
    lake = os.path.join(workdir, "lake")
    if os.path.isdir(lake):
        shutil.rmtree(lake)
    n_members = max(50, int(500 * scale))
    n_providers = max(10, int(40 * min(scale, 5)))
    claims_per_day = max(100, int(2000 * scale))

    members = {"M%07d" % i: [rng.choice(PLANS), rng.choice(STATES)] for i in range(1, n_members + 1)}
    providers = ["P%05d" % i for i in range(1, n_providers + 1)]
    manifest = {"seed": seed, "scale": scale, "members": n_members, "providers": n_providers,
                "defects_in_data": sorted(d for d in defects if d == "D07"), "days": {}}

    _write(os.path.join(lake, "providers", "providers.csv"), ["provider_id", "provider_name", "specialty"],
           [[p, "Provider %s Clinic" % p[1:], rng.choice(SPECIALTIES)] for p in providers])
    os.makedirs(os.path.join(lake, "reference"), exist_ok=True)
    shutil.copy(os.path.join(config.CONTRACTS, "place_of_service_map.csv"),
                os.path.join(lake, "reference", "place_of_service_map.csv"))

    next_claim = 1
    issued = []  # (claim_id, member_id, provider_id, service_date, pos, received_at) of valid new claims

    def new_claim(day, member=None, provider=None, service_date=None, amount=None, pos=None, received=None):
        nonlocal next_claim
        cid = "C%09d" % next_claim
        next_claim += 1
        received = received or _local_ts(rng, day)
        sdate = service_date if service_date is not None else (day - dt.timedelta(days=rng.randint(0, 45))).strftime("%m/%d/%Y")
        row = [cid, member if member is not None else rng.choice(list(members)),
               provider if provider is not None else rng.choice(providers), sdate,
               pos or _pos(rng), str(amount if amount is not None else _amount(rng)),
               received.isoformat(), _utc_text(received)]
        return row

    for i, day in enumerate(days):
        ymd = day.strftime("%Y%m%d")
        counts = {}
        # 1. Member snapshot: from day 2 on, about 4% of members change plan (drives SCD Type 2).
        if i > 0:
            changed = rng.sample(list(members), max(1, int(n_members * 0.04)))
            for m in changed:
                members[m][0] = rng.choice([p for p in PLANS if p != members[m][0]])
            counts["member_plan_changes"] = len(changed)
        _write(os.path.join(lake, "members", day.strftime("%Y/%m/%d"), "members_%s.csv" % ymd),
               ["member_id", "plan_code", "state"], [[m, v[0], v[1]] for m, v in members.items()])

        rows = []
        # 2. New, valid claims.
        new_rows = [new_claim(day) for _ in range(claims_per_day)]
        rows += new_rows
        counts["new_valid"] = len(new_rows)
        # 3. Adjusted claims (CDC updates): a claim from an earlier day is re-sent with a new amount.
        if issued:
            ups = rng.sample(issued, max(1, int(claims_per_day * 0.03)))
            for u in ups:
                ts = _local_ts(rng, day)
                rows.append([u[0], u[1], u[2], u[3], u[4], str(_amount(rng)), u[5], _utc_text(ts)])
            counts["updates"] = len(ups)
        # 4. Invalid rows a correct pipeline must reject with a reason.
        bad = max(1, claims_per_day // 400)
        for _ in range(bad):
            rows.append(new_claim(day, member=""))                                   # MISSING_MEMBER_ID
            rows.append(new_claim(day, service_date=rng.choice(["02/30/2026", "2026-13-01", "", "N/A"])))  # INVALID_SERVICE_DATE
            rows.append(new_claim(day, amount=rng.choice(["-125.00", "abc", ""])))   # INVALID_AMOUNT
            rows.append(new_claim(day, member="M9%06d" % rng.randint(0, 999999)))    # UNKNOWN_MEMBER (orphan)
            rows.append(new_claim(day, provider="P9%04d" % rng.randint(0, 9999)))    # UNKNOWN_PROVIDER (orphan)
            rows.append(new_claim(day, pos="99"))                                    # UNKNOWN_POS
        counts["invalid"] = bad * 6
        # 5. Exact duplicates: the client sent the same line twice.
        dups = rng.sample(new_rows, max(1, claims_per_day // 200))
        rows += [list(r) for r in dups]
        counts["exact_duplicates"] = len(dups)
        # 6. Late-arriving claims (day 4 only): received and last updated on day 1, delivered 3 days late.
        if i == 3:
            for _ in range(6):
                rows.append(new_claim(day, received=_local_ts(rng, days[0])))
            counts["late_arriving"] = 6
        issued += [(r[0], r[1], r[2], r[3], r[4], dt.datetime.fromisoformat(r[6])) for r in new_rows]

        rng.shuffle(rows)
        header = FEED_COLUMNS
        if "D07" in defects and i == 3:
            # Schema drift: the client swapped two columns and added a new one, without telling anyone.
            header = DRIFT_COLUMNS
            idx = [FEED_COLUMNS.index(c) for c in DRIFT_COLUMNS[:-1]]
            rows = [[r[j] for j in idx] + ["FINAL"] for r in rows]
            counts["schema_drift"] = True
        counts["rows_in_file"] = len(rows)
        _write(os.path.join(lake, "claims", "client=%s" % CLIENT, day.strftime("%Y/%m/%d"), "claims_%s.csv" % ymd),
               header, rows)
        manifest["days"][day.isoformat()] = counts

    with open(os.path.join(lake, "_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return manifest


def _write(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
