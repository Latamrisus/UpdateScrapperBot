from common.schemas.schemas import ApiErrorResponse


class ScrapperClientError(RuntimeError):
    """Base class for Scrapper-API related exceptions."""


class ScrapperHTTPError(ScrapperClientError):
    def __init__(self, status_code: int, body: str) -> None:
        super().__init__(f"Unexpected HTTP {status_code}")
        self.status_code = status_code
        self.body = body


class ScrapperApiError(ScrapperClientError):

    def __init__(self, error: ApiErrorResponse) -> None:
        super().__init__(error.description)
        self.error = error
