"""The test oracle: what the warehouse SHOULD contain, worked out independently from the lake files.

It does not import any pipeline code. It reads the source files by column name, the business rules
from contracts/ (the mapping spec), and applies the rules in plain Python with Decimal arithmetic.
If the pipeline and the oracle disagree, one of them is wrong, and that is the point of a test.
"""
import csv
import datetime as dt
import glob
import os
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _date(text):
    try:
        return dt.datetime.strptime(text, "%m/%d/%Y").date()
    except (TypeError, ValueError):
        return None


def _money(text):
    try:
        v = Decimal(text)
    except (InvalidOperation, TypeError):
        return None
    return v if v.is_finite() and v.as_tuple().exponent >= -2 else None


class Oracle:
    def __init__(self, workdir):
        lake = os.path.join(workdir, "lake")
        self.pos_map = {r["pos_code"]: r["service_category"]
                        for r in _read(os.path.join(ROOT, "contracts", "place_of_service_map.csv"))}
        self.providers = {r["provider_id"] for r in _read(os.path.join(lake, "providers", "providers.csv"))}

        self.claim_files = {}   # load_date -> path
        for p in sorted(glob.glob(os.path.join(lake, "claims", "client=*", "*", "*", "*", "claims_*.csv"))):
            d = dt.datetime.strptime(os.path.basename(p)[7:15], "%Y%m%d").date()
            self.claim_files[d] = p
        self.days = sorted(self.claim_files)

        # Member snapshots -> the SCD Type 2 history we expect.
        self.snapshots = {}
        for d in self.days:
            y, m, dd = d.strftime("%Y"), d.strftime("%m"), d.strftime("%d")
            path = os.path.join(lake, "members", y, m, dd, "members_%s.csv" % d.strftime("%Y%m%d"))
            self.snapshots[d] = {r["member_id"]: (r["plan_code"], r["state"]) for r in _read(path)}
        self.member_history = defaultdict(list)  # member_id -> [(plan, state, valid_from, valid_to)]
        for d in self.days:
            for mid, attrs in self.snapshots[d].items():
                hist = self.member_history[mid]
                if not hist:
                    hist.append([attrs[0], attrs[1], dt.date(1900, 1, 1), dt.date(9999, 12, 31)])
                elif (hist[-1][0], hist[-1][1]) != attrs:
                    hist[-1][3] = d - dt.timedelta(days=1)
                    hist.append([attrs[0], attrs[1], d, dt.date(9999, 12, 31)])

        # Claims: apply the mapping spec file by file, in load order.
        self.received = {}                     # load_date -> rows in the file
        self.rejects = {}                      # load_date -> Counter(reason)
        self.reject_ids = defaultdict(set)     # load_date -> {(claim_id, reason)}
        self.claims = {}                       # claim_id -> expected final fact row (latest version wins)
        self.headers = {}
        self.adjusted = set()                  # claim_ids that were updated by a later file
        known_members = set()
        for d in self.days:
            path = self.claim_files[d]
            with open(path, newline="", encoding="utf-8") as f:
                self.headers[d] = next(csv.reader(f))
            rows = _read(path)
            known_members |= set(self.snapshots[d])
            self.received[d] = len(rows)
            reasons, seen = Counter(), set()
            for r in rows:
                cid = r["claim_id"]
                sdate, amount = _date(r["service_date"]), _money(r["paid_amount"])
                if cid in seen:
                    reason = "DUPLICATE_IN_BATCH"
                elif not r["member_id"]:
                    reason = "MISSING_MEMBER_ID"
                elif sdate is None or sdate > d:
                    reason = "INVALID_SERVICE_DATE"
                elif amount is None or amount < 0:
                    reason = "INVALID_AMOUNT"
                elif r["member_id"] not in known_members:
                    reason = "UNKNOWN_MEMBER"
                elif r["provider_id"] not in self.providers:
                    reason = "UNKNOWN_PROVIDER"
                elif r["place_of_service"] not in self.pos_map:
                    reason = "UNKNOWN_POS"
                else:
                    reason = None
                seen.add(cid)
                if reason:
                    reasons[reason] += 1
                    self.reject_ids[d].add((cid, reason))
                    continue
                if cid in self.claims and self.claims[cid]["load_date"] < d:
                    self.adjusted.add(cid)  # CDC update: a later file re-sent this claim
                self.claims[cid] = {
                    "claim_id": cid, "member_id": r["member_id"], "provider_id": r["provider_id"],
                    "service_date": sdate, "place_of_service": r["place_of_service"],
                    "service_category": self.pos_map[r["place_of_service"]], "paid_amount": amount,
                    # Business rule: received_date is the client's LOCAL calendar date, as written in received_at.
                    "received_date": dt.datetime.fromisoformat(r["received_at"]).date(),
                    "updated_at": dt.datetime.strptime(r["updated_at"], "%Y-%m-%d %H:%M:%S"),
                    "load_date": d,
                }
            self.rejects[d] = reasons

    # Convenience views used by several tests
    def total_paid(self):
        return sum((c["paid_amount"] for c in self.claims.values()), Decimal("0"))

    def paid_by_provider(self):
        out = defaultdict(Decimal)
        for c in self.claims.values():
            out[c["provider_id"]] += c["paid_amount"]
        return dict(out)

    def plan_at(self, member_id, on_date):
        for plan, state, vf, vt in self.member_history[member_id]:
            if vf <= on_date <= vt:
                return plan
        return None

    def current_plan(self, member_id):
        return self.member_history[member_id][-1][0]
