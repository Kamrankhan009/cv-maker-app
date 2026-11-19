from fastapi import APIRouter

from app.api.v1 import ats, auth, devices, export, resumes, templates

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(devices.router)
api_router.include_router(templates.admin_router)
api_router.include_router(templates.mobile_router)
api_router.include_router(resumes.router)
api_router.include_router(ats.router)
api_router.include_router(export.router)
