from core.errors import DomainError

from domain import assets, joints, survey_store


def sign(conn, key, body, inspector):
    joint = joints.get(conn, key, lock=True)
    if joint["state"] != "trial" or joint["assembler_id"] == inspector:
        raise DomainError(409, "An independent inspector must sign an unfilled trial joint")
    survey = survey_store.latest(conn, key)
    if not survey or survey["predicted_rise"] is None:
        raise DomainError(409, "The current face needs a completed dimensional forecast")
    if joint["needs_flip"] and survey["face"] != "reverse":
        raise DomainError(409, "A seam misaligned on the front requires a reverse-face gauge check")
    station = assets.station(conn, joint["station_id"])
    if max(body.gauge_gap, survey["seam_offset"]) > station["seam_limit"]:
        raise DomainError(409, "The measured seam remains wider than the dry assembly allowance")
    if body.fill_mm > station["fill_limit"] or abs(body.fill_mm-survey["observed_rise"]) > .5:
        raise DomainError(409, "Filler must match the observed step height within 0.5 mm and the station limit")
    out = conn.execute(
        "INSERT INTO joint_fill_receipts(joint_id,survey_id,inspector_id,fill_mm,gauge_gap,material) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (key, survey["id"], inspector, body.fill_mm, body.gauge_gap, body.material),
    ).fetchone()
    conn.execute("UPDATE trial_joints SET state='filled' WHERE id=%s", (key,))
    return out
