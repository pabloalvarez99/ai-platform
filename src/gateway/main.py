"""FastAPI entry point for the AI Platform gateway."""

from fastapi import FastAPI

from gateway import __version__


def create_app() -> FastAPI:
    """Build the gateway application."""

    application = FastAPI(
        title="AI Platform Gateway",
        version=__version__,
        description="Free-path operations edge for the five-project AI portfolio.",
    )

    @application.get("/health", tags=["operations"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "gateway"}

    return application


app = create_app()
