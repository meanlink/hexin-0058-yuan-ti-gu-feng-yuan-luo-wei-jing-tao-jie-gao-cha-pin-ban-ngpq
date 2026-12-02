from fastapi import APIRouter

from domain import catalog_routes, joint_routes

router = APIRouter()
router.include_router(catalog_routes.router)
router.include_router(joint_routes.router)
