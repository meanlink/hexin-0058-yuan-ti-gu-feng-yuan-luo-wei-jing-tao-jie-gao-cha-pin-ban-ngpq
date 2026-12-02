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
        "SELECT id,face,seam_offset,observed_rise,predicted_rise FROM joint_surveys WHERE joint_id=%s ORDER BY id",
        (key,),
    ).fetchall(), "fill": conn.execute("SELECT * FROM joint_fill_receipts WHERE joint_id=%s", (key,)).fetchone()}
