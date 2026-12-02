from contextlib import contextmanager
from random import Random

from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain import filling, joints, pairings, surveys
from domain.contracts import FillInput, SurveyInput


def plain(value):
    """Mirror what PostgreSQL returns: a JSON/JSONB column comes back as plain Python data."""
    if isinstance(value, Jsonb):
        return value.obj
    return value


FEATURES = ("lip_delta", "bow_mm", "width_delta", "shrink_pct", "chamfer_deg")


def make_library(n=120):
    rng = Random(58)
    rows = []
    for i in range(n):
        lip, bow, width = rng.uniform(.1, 1.4), rng.uniform(.05, 1.5), rng.uniform(0, 3)
        rise = .35 + 1.4 * lip + 1.15 * bow + rng.uniform(-.08, .08)
        rows.append({"id": i + 1, "lip_delta": lip, "bow_mm": bow, "width_delta": width,
                     "shrink_pct": rng.uniform(3, 10), "chamfer_deg": rng.uniform(8, 35),
                     "measured_rise": rise})
    return rows


class Cursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def executemany(self, _sql, seq):
        for survey_id, feature, coefficient in seq:
            self.conn.tables["rise_drivers"].append(
                {"survey_id": survey_id, "feature": feature, "coefficient": coefficient})


class FakeConn:
    """Minimal in-memory connection reproducing the SQL shapes the domain code issues."""

    def __init__(self):
        self.tables = {
            "users": [{"id": 1, "username": "operator", "role": "operator"},
                      {"id": 2, "username": "admin", "role": "admin"}],
            "stair_stations": [{"id": 1, "label": "YARD-03", "seam_limit": 1.2, "fill_limit": 3}],
            "clay_tiles": [{"id": 1, "code": "CLAY-A", "mold": "MOLD-15", "lip_mm": 1.1,
                            "width_mm": 18.0, "firing_class": "S2"},
                           {"id": 2, "code": "CLAY-B", "mold": "MOLD-15", "lip_mm": 1.8,
                            "width_mm": 18.2, "firing_class": "S2"}],
            "fired_trial_library": make_library(),
            "trial_joints": [], "jobs": [], "joint_surveys": [],
            "rise_pairings": [], "rise_drivers": [], "joint_fill_receipts": [],
        }
        self.ids = {t: 0 for t in self.tables}

    @contextmanager
    def transaction(self):
        yield self

    def cursor(self):
        return Cursor(self)

    def _next(self, table):
        self.ids[table] += 1
        return self.ids[table]

    def _add(self, table, row):
        row = {"id": self._next(table), **row}
        self.tables[table].append(row)
        return row

    def execute(self, sql, params=()):
        s = " ".join(sql.split())
        return Executor(self, s, params).run()


class Executor:
    def __init__(self, conn, sql, params):
        self.conn, self.sql, self.params = conn, sql, params

    def run(self):
        c, sql, p = self.conn, self.sql, self.params
        t = c.tables

        if sql.startswith("INSERT INTO jobs"):
            job = c._add("jobs", {"kind": p[0], "payload": plain(p[1]), "status": "queued",
                                  "result": None, "error": None, "completed_at": None})
            return Rows([{k: job[k] for k in ("id", "kind", "status")}])

        if sql.startswith("INSERT INTO joint_surveys"):
            survey = c._add("joint_surveys", {
                "joint_id": p[0], "job_id": p[1], "face": p[2], "seam_offset": p[3],
                "observed_rise": p[4], "bow_mm": p[5], "shrink_pct": p[6],
                "chamfer_deg": p[7], "predicted_rise": None, "holdout_mae": None})
            return Rows([survey])

        if sql.startswith("INSERT INTO rise_pairings"):
            pairing = c._add("rise_pairings", {
                "joint_id": p[0], "front_survey_id": p[1], "reverse_survey_id": p[2],
                "job_id": p[3], "status": "pending", "holdout_mae": None,
                "front_predicted_rise": None, "reverse_predicted_rise": None,
                "observed_delta": None, "predicted_delta": None, "delta_mismatch": None,
                "drivers": [], "checked_at": None})
            return Rows([pairing])

        if sql.startswith("INSERT INTO joint_fill_receipts"):
            receipt = c._add("joint_fill_receipts", {
                "joint_id": p[0], "survey_id": p[1], "pairing_id": p[2], "inspector_id": p[3],
                "fill_mm": p[4], "gauge_gap": p[5], "material": p[6]})
            return Rows([receipt])

        if sql.startswith("UPDATE trial_joints SET needs_flip"):
            for j in t["trial_joints"]:
                if j["id"] == p[0]:
                    j["needs_flip"] = True
            return Rows([])
        if sql.startswith("UPDATE trial_joints SET state"):
            state = "filled" if "state='filled'" in sql else p[1]
            for j in t["trial_joints"]:
                if j["id"] == p[0]:
                    j["state"] = state
            return Rows([])
        if sql.startswith("UPDATE jobs SET payload"):
            job = next(j for j in t["jobs"] if j["id"] == p[-1])
            key = "pairing_id" if "pairing_id" in sql else "survey_id"
            job["payload"] = {key: p[0]}
            return Rows([])
        if sql.startswith("UPDATE rise_pairings SET status='superseded' WHERE joint_id"):
            for r in t["rise_pairings"]:
                if r["joint_id"] == p[0] and r["status"] != "superseded":
                    r["status"] = "superseded"
            return Rows([])
        if sql.startswith("UPDATE rise_pairings SET status='superseded' WHERE id"):
            for r in t["rise_pairings"]:
                if r["id"] == p[0]:
                    r["status"] = "superseded"
            return Rows([])
        if sql.startswith("UPDATE rise_pairings SET job_id"):
            pairing = next(r for r in t["rise_pairings"] if r["id"] == p[-1])
            pairing.update({"job_id": p[0], "status": "pending", "holdout_mae": None,
                            "front_predicted_rise": None, "reverse_predicted_rise": None,
                            "observed_delta": None, "predicted_delta": None, "delta_mismatch": None,
                            "drivers": [], "checked_at": None})
            return Rows([])
        if sql.startswith("UPDATE rise_pairings SET status=%s"):
            pairing = next(r for r in t["rise_pairings"] if r["id"] == p[-1])
            (pairing.update({"status": p[0], "holdout_mae": p[1], "front_predicted_rise": p[2],
                             "reverse_predicted_rise": p[3], "observed_delta": p[4],
                             "predicted_delta": p[5], "delta_mismatch": p[6],
                             "drivers": plain(p[7]), "checked_at": "now"}))
            return Rows([pairing])
        if sql.startswith("UPDATE joint_surveys SET predicted_rise"):
            survey = next(s for s in t["joint_surveys"] if s["id"] == p[2])
            survey["predicted_rise"], survey["holdout_mae"] = p[0], p[1]
            return Rows([])
        if sql.startswith("DELETE FROM rise_drivers"):
            t["rise_drivers"] = [d for d in t["rise_drivers"] if d["survey_id"] != p[0]]
            return Rows([])

        if sql.startswith("SELECT status FROM jobs"):
            return Rows([{"status": j["status"]} for j in t["jobs"] if j["id"] == p[0]])
        if sql.startswith("SELECT * FROM trial_joints"):
            rows = [j for j in t["trial_joints"] if j["id"] == p[0]]
            return Rows(rows)
        if sql.startswith("SELECT * FROM stair_stations"):
            return Rows([s for s in t["stair_stations"] if s["id"] == p[0]])
        if sql.startswith("SELECT * FROM clay_tiles WHERE id=ANY"):
            return Rows([x for x in t["clay_tiles"] if x["id"] in p[0]])
        if sql.startswith("SELECT * FROM fired_trial_library"):
            return Rows(list(t["fired_trial_library"]))
        if sql.startswith("SELECT * FROM joint_surveys WHERE id="):
            return Rows([s for s in t["joint_surveys"] if s["id"] == p[0]])
        if "FROM joint_surveys WHERE joint_id=%s AND face=%s" in sql:
            rows = [s for s in t["joint_surveys"] if s["joint_id"] == p[0] and s["face"] == p[1]]
            return Rows(rows[-1:])
        if "FROM joint_surveys WHERE joint_id=%s ORDER BY id DESC LIMIT 1" in sql:
            rows = [s for s in t["joint_surveys"] if s["joint_id"] == p[0]]
            return Rows(rows[-1:])
        if "FROM joint_surveys WHERE id IN" in sql:
            ids = set(p)
            return Rows([{k: s[k] for k in ("id", "face", "seam_offset", "observed_rise")}
                         for s in t["joint_surveys"] if s["id"] in ids])
        if "FROM joint_surveys WHERE joint_id=%s ORDER BY id" in sql:
            rows = [s for s in t["joint_surveys"] if s["joint_id"] == p[0]]
            return Rows([{k: s[k] for k in
                          ("id", "face", "seam_offset", "observed_rise", "predicted_rise", "holdout_mae")}
                         for s in rows])
        if sql.startswith("SELECT * FROM rise_pairings WHERE id="):
            return Rows([r for r in t["rise_pairings"] if r["id"] == p[0]])
        if "FROM rise_pairings WHERE joint_id=%s AND status<>'superseded'" in sql:
            rows = [r for r in t["rise_pairings"]
                    if r["joint_id"] == p[0] and r["status"] != "superseded"]
            return Rows(rows[-1:])
        if "FROM rise_pairings WHERE joint_id=%s ORDER BY id" in sql:
            return Rows(list(r for r in t["rise_pairings"] if r["joint_id"] == p[0]))
        if sql.startswith("SELECT feature,coefficient FROM rise_drivers"):
            return Rows([{"feature": d["feature"], "coefficient": d["coefficient"]}
                         for d in t["rise_drivers"] if d["survey_id"] == p[0]])
        if sql.startswith("SELECT r.*, p."):
            receipt = next((x for x in t["joint_fill_receipts"] if x["joint_id"] == p[0]), None)
            if receipt is None:
                return Rows([])
            pairing = next((r for r in t["rise_pairings"] if r["id"] == receipt["pairing_id"]), None)
            joined = dict(receipt)
            if pairing:
                for col in ("front_survey_id", "reverse_survey_id", "holdout_mae",
                            "front_predicted_rise", "reverse_predicted_rise", "observed_delta",
                            "predicted_delta", "delta_mismatch"):
                    joined[col] = pairing[col]
            return Rows([joined])
        raise AssertionError(f"unhandled SQL: {sql}")


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def new_joint(conn, *, needs_flip=False, state="trial"):
    return conn._add("trial_joints", {
        "station_id": 1, "low_tile": 1, "high_tile": 2, "assembler_id": 1,
        "needs_flip": needs_flip, "state": state})


def survey_body(observed_rise, *, seam=1.0, face="reverse", bow=0.5, shrink=6.0, chamfer=20.0):
    return SurveyInput(face=face, seam_offset=seam, observed_rise=observed_rise,
                       bow_mm=bow, shrink_pct=shrink, chamfer_deg=chamfer)


def add_front(conn, joint_id, observed_rise):
    # Front surveys keep the legacy single-face forecast path.
    out = surveys.record(conn, joint_id, survey_body(observed_rise, face="front", seam=1.7))
    job = next(j for j in conn.tables["jobs"] if j["id"] == out["job_id"])
    surveys.execute(conn, job["payload"]["survey_id"])
    return out


def run_pairing(conn, pairing_id):
    result = pairings.execute(conn, pairing_id)
    # Mirror queue_worker.perform_one: a clean run marks the job succeeded.
    job_id = pairings.get(conn, pairing_id)["job_id"]
    for job in conn.tables["jobs"]:
        if job["id"] == job_id:
            job["status"] = "succeeded"
    return result


def fill_body(observed_rise, *, gauge=0.8, material="clay-slip"):
    return FillInput(fill_mm=observed_rise, gauge_gap=gauge, material=material)
