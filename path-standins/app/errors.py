class ServiceError(Exception):
    """An expected problem (not found, wrong state...). The API turns it into an HTTP error."""

    def __init__(self, status: int, message: str, code: str = "error"):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


def not_found(what: str) -> ServiceError:
    return ServiceError(404, f"{what} not found", "not_found")
