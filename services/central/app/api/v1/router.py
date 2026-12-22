from fastapi import APIRouter

from .endpoints import auth, challenges, children, executions, results, sessions, system, users

api_router = APIRouter(prefix="/api/v1")
for module in (system, auth, users, children, challenges, sessions, executions, results):
    api_router.include_router(module.router)
