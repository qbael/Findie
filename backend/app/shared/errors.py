from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException


class ApiError(Exception):
    def __init__(self, status, title):
        self.status = self.status_code = status
        self.title = str(title)
        super().__init__(self.title)


def problem(status, title, **extra):
    return JSONResponse(
        {"type": "about:blank", "title": title, "status": status, **extra},
        status_code=status,
        media_type="application/problem+json",
    )


def install_error_handlers(app):
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return problem(exc.status, exc.title)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = {}
        for error in exc.errors():
            key = ".".join(
                str(v) for v in error["loc"] if v not in {"body", "query", "path"}
            )
            errors.setdefault(key, []).append(error["msg"])
        return problem(400, "One or more validation errors occurred.", errors=errors)

    @app.exception_handler(IntegrityError)
    async def conflict(request: Request, exc: IntegrityError):
        return problem(
            409,
            "The resource changed or conflicts with an existing record; reload before retrying.",
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return problem(exc.status_code, str(exc.detail))
