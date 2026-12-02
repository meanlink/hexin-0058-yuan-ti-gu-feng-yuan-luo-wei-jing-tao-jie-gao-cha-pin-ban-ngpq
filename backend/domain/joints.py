from core.errors import DomainError

from domain import assets


def get(conn, key, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = conn.execute("SELECT * FROM trial_joints WHERE id=%s" + suffix, (key,)).fetchone()
    if row is None:
        raise DomainError(404, "Stair trial joint not found")
    return row


def create(conn, body, actor):
    assets.station(conn, body.station_id)
    lo, hi = assets.tiles(conn, body.low_tile, body.high_tile)
    if lo["mold"] != hi["mold"] or lo["firing_class"] != hi["firing_class"]:
        raise DomainError(409, "Only pieces from one mold and firing class may form a dry joint")
    return conn.execute(
        "INSERT INTO trial_joints(station_id,low_tile,high_tile,assembler_id) VALUES (%s,%s,%s,%s) RETURNING *",
        (body.station_id, lo["id"], hi["id"], actor),
    ).fetchone()


def detail(conn, key):
    return {**get(conn, key), "surveys": conn.execute(
        "SELECT id,face,seam_offset,observed_rise,predicted_rise,holdout_mae FROM joint_surveys "
        "WHERE joint_id=%s ORDER BY id",
        (key,),
    ).fetchall(), "pairings": conn.execute(
        "SELECT id,front_survey_id,reverse_survey_id,status,holdout_mae,front_predicted_rise,"
        "reverse_predicted_rise,observed_delta,predicted_delta,delta_mismatch,drivers,"
        "created_at,checked_at FROM rise_pairings WHERE joint_id=%s ORDER BY id",
        (key,),
    ).fetchall(), "fill": conn.execute(
        "SELECT r.*, p.front_survey_id,p.reverse_survey_id,p.holdout_mae,p.front_predicted_rise,"
        "p.reverse_predicted_rise,p.observed_delta,p.predicted_delta,p.delta_mismatch "
        "FROM joint_fill_receipts r LEFT JOIN rise_pairings p ON p.id=r.pairing_id "
        "WHERE r.joint_id=%s",
        (key,),
    ).fetchone()}
