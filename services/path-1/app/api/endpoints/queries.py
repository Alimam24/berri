"""Read-only Path 1 queries."""
from app.schemas import ErrorResponse, QueryRequest, QueryResponse


def register(router, service, protected, errors):
    @router.post("/v1/queries", dependencies=protected, responses={**errors, 404: {"model": ErrorResponse}})
    def query(body: QueryRequest) -> QueryResponse:
        return service.read(body)
