from core.errors import DomainError


def latest(conn, key):
    return conn.execute("SELECT * FROM joint_surveys WHERE joint_id=%s ORDER BY id DESC LIMIT 1", (key,)).fetchone()


def get(conn, key):
    row = conn.execute("SELECT * FROM joint_surveys WHERE id=%s", (key,)).fetchone()
    if not row:
        raise DomainError(404, "Joint survey not found")
    return row


def detail(conn, key):
    return {**get(conn, key), "drivers": conn.execute(
        "SELECT feature,coefficient FROM rise_drivers WHERE survey_id=%s ORDER BY abs(coefficient) DESC", (key,),
    ).fetchall()}
