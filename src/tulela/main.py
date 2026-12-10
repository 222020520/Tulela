"""Local development entry point."""

import uvicorn

from tulela.config import get_settings
from tulela.transport import tls_server_options


def run() -> None:
    settings = get_settings()
    tls_options = tls_server_options(settings)
    uvicorn.run(
        "tulela.api.app:app",
        host=settings.host,
        port=settings.port,
        reload=settings.environment == "development",
        log_level=settings.log_level.lower(),
        **tls_options,
    )


if __name__ == "__main__":
    run()
