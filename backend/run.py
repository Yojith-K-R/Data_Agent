import asyncio
import sys

import uvicorn


def main():
    config = uvicorn.Config(
        "data_agent.main:app",
        host="127.0.0.1",
        port=8000,
    )

    server = uvicorn.Server(config)

    if sys.platform == "win32":
        loop = asyncio.SelectorEventLoop()
    else:
        loop = asyncio.new_event_loop()

    asyncio.set_event_loop(loop)

    try:
        loop.run_until_complete(server.serve())
    finally:
        loop.close()


if __name__ == "__main__":
    main()