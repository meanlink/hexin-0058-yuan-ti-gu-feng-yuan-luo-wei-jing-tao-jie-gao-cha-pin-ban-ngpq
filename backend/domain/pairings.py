from psycopg.types.json import Jsonb

from core.errors import DomainError
from core.jobs import enqueue

from domain import assets, joints, lasso_rise, survey_store

TASK = "check_rise_pairing"


def decide_status(observed_delta, predicted_delta, holdout_mae):
    """Accept when the back-minus-front measured difference is within twice the
    model's hold-out error of the estimated difference."""
    mismatch = abs(observed_delta - predicted_delta)
    return ("accepted" if mismatch <= 2 * holdout_mae else "rejected"), mismatch


def features_for(conn, reading, joint):
    lower, higher = assets.tiles(conn, joint["low_tile"], joint["high_tile"])
    return {**reading, "lip_delta": abs(higher["lip_mm"] - lower["lip_mm"]),
            "width_delta": abs(higher["width_mm"] - lower["width_mm"])}


def get(conn, key, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = conn.execute("SELECT * FROM rise_pairings WHERE id=%s" + suffix, (key,)).fetchone()
    if row is None:
        raise DomainError(404, "Rise pairing not found")
    return row


def _latest_by_face(conn, joint_id, face):
    return conn.execute(
        "SELECT * FROM joint_surveys WHERE joint_id=%s AND face=%s ORDER BY id DESC LIMIT 1",
        (joint_id, face),
    ).fetchone()


def face_exists(conn, joint_id, face):
    return _latest_by_face(conn, joint_id, face) is not None


def active_for_joint(conn, joint_id):
    """The pairing still governing this joint: the newest one that is not superseded."""
    return conn.execute(
        "SELECT * FROM rise_pairings WHERE joint_id=%s AND status<>'superseded' ORDER BY id DESC LIMIT 1",
        (joint_id,),
    ).fetchone()


def open_for_flip(conn, key, job):
    """Pair the newest front and reverse readings of a flip joint, superseding earlier attempts."""
    joint = joints.get(conn, key, lock=True)
    if not joint["needs_flip"]:
        raise DomainError(409, "Two-face rise pairing is only required for a flipped seam")
    front = _latest_by_face(conn, key, "front")
    reverse = _latest_by_face(conn, key, "reverse")
    if not front or not reverse:
        raise DomainError(409, "Both faces need a recorded reading before pairing their rises")
    conn.execute(
        "UPDATE rise_pairings SET status='superseded' WHERE joint_id=%s AND status<>'superseded'",
        (key,),
    )
    return conn.execute(
        "INSERT INTO rise_pairings(joint_id,front_survey_id,reverse_survey_id,job_id,status) "
        "VALUES (%s,%s,%s,%s,'pending') RETURNING *",
        (key, front["id"], reverse["id"], job["id"]),
    ).fetchone()


def retry(conn, key):
    """Re-run the check for the current pairing using the original readings; no new readings registered."""
    pairing = get(conn, key, lock=True)
    if pairing["status"] == "superseded":
        raise DomainError(409, "A superseded pairing cannot be retried; record a fresh reading instead")
    if pairing["status"] == "accepted":
        raise DomainError(409, "An accepted pairing does not need a retry")
    # A pairing stays 'pending' if its estimate raised; the worker records that on
    # the job. Only a failed job may be retried; a still-queued one must not be duplicated.
    job = conn.execute("SELECT status FROM jobs WHERE id=%s", (pairing["job_id"],)).fetchone()
    if job is None:
        raise DomainError(404, "The pairing's forecast job is missing")
    if job["status"] == "queued":
        raise DomainError(409, "The pairing check is still queued")
    joint = joints.get(conn, pairing["joint_id"], lock=True)
    if joint["state"] != "trial":
        raise DomainError(409, "The filled joint can no longer recheck a pairing")
    job = enqueue(conn, TASK, {})
    conn.execute(
        "UPDATE rise_pairings SET job_id=%s,status='pending',holdout_mae=NULL,front_predicted_rise=NULL,"
        "reverse_predicted_rise=NULL,observed_delta=NULL,predicted_delta=NULL,delta_mismatch=NULL,"
        "drivers='[]'::jsonb,checked_at=NULL WHERE id=%s",
        (job["id"], key),
    )
    conn.execute("UPDATE jobs SET payload=jsonb_build_object('pairing_id',%s::bigint) WHERE id=%s",
                 (key, job["id"]))
    return get(conn, key)


def execute(conn, pairing_id):
    pairing = get(conn, pairing_id, lock=True)
    if pairing["status"] == "superseded":
        # A newer reading already replaced this pair. Its late estimate must not
        # touch any shared forecast, so it simply records no result.
        return {**pairing, "note": "skipped: pairing was superseded before its estimate arrived"}
    joint = joints.get(conn, pairing["joint_id"])
    if joint["state"] != "trial":
        conn.execute("UPDATE rise_pairings SET status='superseded' WHERE id=%s", (pairing_id,))
        raise DomainError(409, "The joint was already filled; a late estimate cannot release an old pairing")
    front = survey_store.get(conn, pairing["front_survey_id"])
    reverse = survey_store.get(conn, pairing["reverse_survey_id"])
    samples = conn.execute("SELECT * FROM fired_trial_library ORDER BY id").fetchall()
    if len(samples) < 40:
        raise DomainError(409, "Firing archive supplies fewer than 40 measured joints")
    # One fit on the original model scores both faces, so both rises and the
    # shared holdout error come from the same standardization and coefficients.
    estimator, scaler, mae = lasso_rise.fit(samples)
    front_pred = lasso_rise.predict(estimator, scaler, features_for(conn, front, joint))
    reverse_pred = lasso_rise.predict(estimator, scaler, features_for(conn, reverse, joint))
    selected = lasso_rise.drivers(estimator, scaler)
    observed_delta = reverse["observed_rise"] - front["observed_rise"]
    predicted_delta = reverse_pred - front_pred
    status, mismatch = decide_status(observed_delta, predicted_delta, mae)
    # All evidence lives on this pairing row, so a superseded or late job never
    # overwrites the per-survey forecast another pairing or receipt relies on.
    return conn.execute(
        "UPDATE rise_pairings SET status=%s,holdout_mae=%s,front_predicted_rise=%s,reverse_predicted_rise=%s,"
        "observed_delta=%s,predicted_delta=%s,delta_mismatch=%s,drivers=%s,checked_at=now() "
        "WHERE id=%s RETURNING *",
        (status, mae, front_pred, reverse_pred, observed_delta, predicted_delta, mismatch,
         Jsonb([{"feature": f, "coefficient": c} for f, c in selected]), pairing_id),
    ).fetchone()


def detail(conn, key):
    pairing = get(conn, key)
    faces = conn.execute(
        "SELECT id,face,seam_offset,observed_rise FROM joint_surveys WHERE id IN (%s,%s) ORDER BY id",
        (pairing["front_survey_id"], pairing["reverse_survey_id"]),
    ).fetchall()
    return {**pairing, "surveys": faces}
