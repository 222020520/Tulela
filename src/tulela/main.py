"""Local development entry point."""

import uvicorn

from tulela.config import get_settings


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "tulela.api.app:app",
        host=settings.host,
        port=settings.port,
        reload=settings.environment == "development",
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    run()
