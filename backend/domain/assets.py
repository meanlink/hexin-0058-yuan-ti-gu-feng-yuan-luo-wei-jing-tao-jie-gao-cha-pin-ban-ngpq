from core.errors import DomainError


def station(conn, key):
    row = conn.execute("SELECT * FROM stair_stations WHERE id=%s", (key,)).fetchone()
    if not row:
        raise DomainError(404, "Miniature stair station not found")
    return row


def tiles(conn, low, high):
    found = {p["id"]: p for p in conn.execute("SELECT * FROM clay_tiles WHERE id=ANY(%s)", ([low, high],))}
    if len(found) != 2:
        raise DomainError(404, "Both mold pieces must exist and differ")
    return found[low], found[high]
