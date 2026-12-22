"""Start and poll durable executions."""
from fastapi import Response

from app.schemas import ErrorResponse, ExecutionRequest, ExecutionResponse


def register(router, service, protected, errors):
    @router.post("/v1/executions", dependencies=protected,
              responses={**errors, 409: {"model": ErrorResponse}, 404: {"model": ErrorResponse},
                         202: {"model": ExecutionResponse}})
    def start(body: ExecutionRequest, response: Response) -> ExecutionResponse:
        outcome = service.start(body)
        if outcome["status"] == "processing":
            response.status_code = 202
        return outcome

    @router.get("/v1/executions/{execution_id}", dependencies=protected,
             responses={**errors, 404: {"model": ErrorResponse}})
    def poll(execution_id: str) -> ExecutionResponse:
        return service.poll(execution_id)
