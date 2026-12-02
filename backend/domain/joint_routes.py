from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import filling, joints, pairings, survey_store, surveys
from domain.contracts import FillInput, JointInput, SurveyInput

router = APIRouter(tags=["Dry joints and filling"])


@router.post("/joints", status_code=201)
def joint(body: JointInput, user=Depends(allow("operator"))):
    with transaction() as conn:
        return joints.create(conn, body, user["id"])


@router.get("/joints/{key}")
def view(key: int, _user=Depends(allow())):
    with transaction() as conn:
        return joints.detail(conn, key)


@router.post("/joints/{key}/surveys", status_code=202)
def survey(key: int, body: SurveyInput, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return surveys.record(conn, key, body)


@router.get("/joint-surveys/{key}")
def analysis(key: int, _user=Depends(allow())):
    with transaction() as conn:
        return survey_store.detail(conn, key)


@router.get("/rise-pairings/{key}")
def pairing(key: int, _user=Depends(allow())):
    with transaction() as conn:
        return pairings.detail(conn, key)


@router.post("/rise-pairings/{key}/retry", status_code=202)
def retry_pairing(key: int, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return pairings.retry(conn, key)


@router.post("/joints/{key}/fill", status_code=201)
def fill(key: int, body: FillInput, user=Depends(allow("admin"))):
    with transaction() as conn:
        return filling.sign(conn, key, body, user["id"])
