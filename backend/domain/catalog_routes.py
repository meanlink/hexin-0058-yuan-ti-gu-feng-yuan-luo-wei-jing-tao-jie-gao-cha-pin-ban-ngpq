from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction

router = APIRouter(tags=["Miniature stair pieces"])


@router.get("/stations")
def stations(_user=Depends(allow())):
    with transaction() as conn:
        return conn.execute("SELECT * FROM stair_stations ORDER BY label").fetchall()


@router.get("/tiles")
def tiles(_user=Depends(allow())):
    with transaction() as conn:
        return conn.execute("SELECT * FROM clay_tiles ORDER BY code").fetchall()
