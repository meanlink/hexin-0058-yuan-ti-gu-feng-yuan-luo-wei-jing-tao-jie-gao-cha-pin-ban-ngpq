from core.errors import DomainError

from domain import pairings, surveys


def run(conn, kind, payload):
    if kind == surveys.TASK:
        return surveys.execute(conn, payload["survey_id"])
    if kind == pairings.TASK:
        return pairings.execute(conn, payload["pairing_id"])
    raise DomainError(422, "Unknown clay workshop task")
