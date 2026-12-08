"""Process launcher inside one isolated Canvas mount and network namespace."""
import asyncio
from pathlib import Path


async def bridge(reader, writer, *, unix=None, port=None):
    try:
        connection = asyncio.open_unix_connection(unix) if unix else asyncio.open_connection("127.0.0.1", port)
        upstream_reader, upstream_writer = await connection
    except OSError:
        writer.close()
        return

    async def relay(source, destination):
        try:
            while data := await source.read(65536):
                destination.write(data)
                await destination.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            destination.close()

    await asyncio.gather(relay(reader, upstream_writer), relay(upstream_reader, writer))


async def main():
    socket = Path("/run/canvas/studio.sock")
    socket.unlink(missing_ok=True)
    async def serve_canvas(reader, writer):
        await bridge(reader, writer, port=18445)

    async def serve_models(reader, writer):
        await bridge(reader, writer, unix="/run/canvas/gateway.sock")

    models = await asyncio.start_server(serve_models, "127.0.0.1", 8000)
    canvas = await asyncio.start_unix_server(serve_canvas, str(socket))
    socket.chmod(0o600)
    child = await asyncio.create_subprocess_exec(
        "/runtime/bin/node", "/app/dist/index.js", "serve", "--port", "18445", "--data-dir", "/workspace",
    )
    try:
        return await child.wait()
    finally:
        canvas.close()
        models.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
