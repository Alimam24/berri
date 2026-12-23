"""Public service health."""

def register(router, version, jev_configured):
    @router.get("/health")
    async def health():
        return {"status": "ok", "path": "path_1", "version": version,
                "jev_configured": jev_configured}
