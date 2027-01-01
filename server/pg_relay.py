"""Relay opaque TLS over a private Unix socket, never expose a TCP port externally."""
import asyncio
import os
import sys
from pathlib import Path

SOCKET = Path("/run/navpg/database.sock")

async def pipe(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()

async def relay(reader, writer):
    upstream = None
    tasks = set()
    try:
        if sys.argv[1] == "gateway":
            connect = asyncio.open_connection(os.environ["PGHOST"], int(os.getenv("PGPORT","5432")))
        else:
            connect = asyncio.open_unix_connection(SOCKET)
        remote, upstream = await asyncio.wait_for(connect, 6)
        tasks = {asyncio.create_task(pipe(reader,upstream)), asyncio.create_task(pipe(remote,writer))}
        await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
    except (OSError,TimeoutError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        if upstream:
            upstream.close()
        writer.close()

async def serve():
    if sys.argv[1] == "gateway":
        os.umask(0o077)
        SOCKET.unlink(missing_ok=True)
        server = await asyncio.start_unix_server(relay, SOCKET)
        async with server:
            await server.serve_forever()
    else:
        server = await asyncio.start_server(relay,"127.0.0.1",15432)
        async with server:
            child = await asyncio.create_subprocess_exec(sys.executable,*sys.argv[2:])
            status = await child.wait()
            return status if status >= 0 else 128 - status

if __name__ == "__main__":
    sys.exit(asyncio.run(serve()))
