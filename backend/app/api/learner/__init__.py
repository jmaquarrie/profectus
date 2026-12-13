"""Learner-facing API used by the web app (session auth), mounted at /api."""

from fastapi import APIRouter

from app.api.learner import auth, courses, practice, settings

router = APIRouter(prefix="/api")
router.include_router(auth.router)
router.include_router(courses.router)
router.include_router(practice.router)
router.include_router(settings.router)
