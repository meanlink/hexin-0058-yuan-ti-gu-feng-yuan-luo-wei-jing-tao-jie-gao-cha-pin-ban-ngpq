from core.errors import DomainError
from core.jobs import enqueue

from domain import assets, joints, lasso_rise, survey_store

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
    job = enqueue(conn, TASK, {})
    survey = conn.execute(
        "INSERT INTO joint_surveys(joint_id,job_id,face,seam_offset,observed_rise,bow_mm,shrink_pct,chamfer_deg) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (key, job["id"], body.face, body.seam_offset, body.observed_rise, body.bow_mm, body.shrink_pct, body.chamfer_deg),
    ).fetchone()
    conn.execute("UPDATE jobs SET payload=jsonb_build_object('survey_id',%s::bigint) WHERE id=%s",
                 (survey["id"], job["id"]))
    return survey


def execute(conn, survey_id):
    reading = survey_store.get(conn, survey_id)
    joint = joints.get(conn, reading["joint_id"])
    lower, higher = assets.tiles(conn, joint["low_tile"], joint["high_tile"])
    features = {**reading, "lip_delta": abs(higher["lip_mm"]-lower["lip_mm"]),
                "width_delta": abs(higher["width_mm"]-lower["width_mm"])}
    samples = conn.execute("SELECT * FROM fired_trial_library ORDER BY id").fetchall()
    if len(samples) < 40:
        raise DomainError(409, "Firing archive supplies fewer than 40 measured joints")
    prediction, mae, selected = lasso_rise.estimate(samples, features)
    conn.execute("UPDATE joint_surveys SET predicted_rise=%s,holdout_mae=%s WHERE id=%s", (prediction, mae, survey_id))
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO rise_drivers(survey_id,feature,coefficient) VALUES (%s,%s,%s)",
                           [(survey_id, *row) for row in selected])
    return survey_store.detail(conn, survey_id)
