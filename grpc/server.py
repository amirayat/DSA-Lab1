"""
server.py
Entry point — starts the gRPC server on the configured port.
"""
import asyncio
import logging
import signal

from app.settings import settings
from app.grpc_server import serve
from app.db import close_pool


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


async def main():
    server = await serve(settings.GRPC_PORT)

    # Handle Ctrl+C gracefully
    stop_event = asyncio.Event()

    def _shutdown(*_):
        logging.info("Shutdown signal received")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown)
        except NotImplementedError:
            # Windows doesn't support add_signal_handler for SIGTERM
            pass

    await stop_event.wait()

    logging.info("Stopping gRPC server...")
    await server.stop(grace=5)
    await close_pool()
    logging.info("Server stopped.")


if __name__ == "__main__":
    asyncio.run(main())