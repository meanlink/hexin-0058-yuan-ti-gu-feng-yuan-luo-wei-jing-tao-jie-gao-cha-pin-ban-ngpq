from core.errors import DomainError
from core.jobs import enqueue

from domain import assets, joints, lasso_rise, pairings, survey_store

TASK = "select_rise_drivers"


def record(conn, key, body):
    joint = joints.get(conn, key, lock=True)
    if joint["state"] != "trial":
        raise DomainError(409, "The filled joint can no longer be resurveyed")
    old = survey_store.latest(conn, key)
    if body.face == "reverse" and (not old or not joint["needs_flip"]):
        raise DomainError(409, "Reverse-face review is only for a front seam that was found misaligned")
    station = assets.station(conn, joint["station_id"])
    if body.face == "front" and body.seam_offset > station["seam_limit"]:
        conn.execute("UPDATE trial_joints SET needs_flip=true WHERE id=%s", (key,))
        joint["needs_flip"] = True

    other_face = "reverse" if body.face == "front" else "front"
    # Once a joint is flipped, any new reading of either face refreshes the
    # two-face pairing (the other face keeps its latest reading). Before the flip
    # there is no reverse reading yet, so a front survey still uses the legacy path.
    opens_pairing = joint["needs_flip"] and pairings.face_exists(conn, key, other_face)

    if opens_pairing:
        # The pairing job owns this survey's job_id; the joint is signed on the pairing.
        pairing_job = enqueue(conn, pairings.TASK, {})
        survey = conn.execute(
            "INSERT INTO joint_surveys(joint_id,job_id,face,seam_offset,observed_rise,bow_mm,shrink_pct,"
            "chamfer_deg) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
            (key, pairing_job["id"], body.face, body.seam_offset, body.observed_rise, body.bow_mm,
             body.shrink_pct, body.chamfer_deg),
        ).fetchone()
        pairing = pairings.open_for_flip(conn, key, pairing_job)
        conn.execute("UPDATE jobs SET payload=jsonb_build_object('pairing_id',%s::bigint) WHERE id=%s",
                     (pairing["id"], pairing_job["id"]))
        return {**survey, "pairing_id": pairing["id"]}

    job = enqueue(conn, TASK, {})
    survey = conn.execute(
        "INSERT INTO joint_surveys(joint_id,job_id,face,seam_offset,observed_rise,bow_mm,shrink_pct,chamfer_deg) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (key, job["id"], body.face, body.seam_offset, body.observed_rise, body.bow_mm, body.shrink_pct,
         body.chamfer_deg),
    ).fetchone()
    conn.execute("UPDATE jobs SET payload=jsonb_build_object('survey_id',%s::bigint) WHERE id=%s",
                 (survey["id"], job["id"]))
    return survey


def execute(conn, survey_id):
    reading = survey_store.get(conn, survey_id)
    joint = joints.get(conn, reading["joint_id"])
    features = pairings.features_for(conn, reading, joint)
    samples = conn.execute("SELECT * FROM fired_trial_library ORDER BY id").fetchall()
    if len(samples) < 40:
        raise DomainError(409, "Firing archive supplies fewer than 40 measured joints")
    prediction, mae, selected = lasso_rise.estimate(samples, features)
    conn.execute("UPDATE joint_surveys SET predicted_rise=%s,holdout_mae=%s WHERE id=%s", (prediction, mae, survey_id))
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO rise_drivers(survey_id,feature,coefficient) VALUES (%s,%s,%s)",
                           [(survey_id, *row) for row in selected])
    return survey_store.detail(conn, survey_id)
