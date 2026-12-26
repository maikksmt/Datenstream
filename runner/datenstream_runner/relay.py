"""TLS-Strecke zum Ingest mit geprüftem Zertifikat.

Das RTMPS von FFmpeg 7.1 prüft das Serverzertifikat nicht und bietet dafür keine Option.
FFmpeg spricht deshalb nur mit diesem lokalen Endpunkt; Python baut die TLS-Verbindung mit
Zertifikats- und Namensprüfung auf und reicht die Bytes unverändert durch.

Eine Ereignisschleife statt zweier Threads: Gleichzeitiges Lesen und Schreiben auf einem
blockierenden SSLSocket kann sich gegenseitig sperren.
"""

import asyncio
import contextlib
import socket
import ssl
import threading

CHUNK = 65536
CONNECT_TIMEOUT = 10


class Relay:
    def __init__(self, host: str, port: int, *, context: ssl.SSLContext | None = None):
        self._target = (host, port)
        self._context = context or ssl.create_default_context()
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port: int = self._listener.getsockname()[1]
        self.error = ""
        self._loop = asyncio.new_event_loop()
        self._task = self._loop.create_task(self._serve())
        self._thread = threading.Thread(target=self._run, name="tls-relay", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        with contextlib.suppress(asyncio.CancelledError):
            self._loop.run_until_complete(self._task)
        self._loop.close()

    async def _serve(self) -> None:
        self._listener.setblocking(False)
        try:
            # Genau eine Verbindung je Encoder; ein Neustart bekommt eine neue Strecke.
            local, _ = await self._loop.sock_accept(self._listener)
        finally:
            self._listener.close()
        reader, writer = await asyncio.open_connection(sock=local)
        remote = None
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                far_reader, remote = await asyncio.open_connection(
                    *self._target, ssl=self._context, server_hostname=self._target[0]
                )
            # Endet eine Richtung, endet die ganze Strecke; der Encoder bemerkt es sofort.
            directions = [
                asyncio.ensure_future(self._copy(reader, remote)),
                asyncio.ensure_future(self._copy(far_reader, writer)),
            ]
            try:
                await asyncio.wait(directions, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in directions:
                    task.cancel()
                await asyncio.gather(*directions, return_exceptions=True)
        except ssl.SSLCertVerificationError:
            self.error = "Das Zertifikat des Ingest-Servers ist ungültig"
        except OSError as exc:  # schließt TimeoutError ein
            self.error = f"Ingest-Server nicht erreichbar ({type(exc).__name__})"
        finally:
            for end in filter(None, (writer, remote)):
                end.close()
                with contextlib.suppress(OSError, TimeoutError):
                    async with asyncio.timeout(2):
                        await end.wait_closed()

    @staticmethod
    async def _copy(source: asyncio.StreamReader, target: asyncio.StreamWriter) -> None:
        while data := await source.read(CHUNK):
            target.write(data)
            await target.drain()

    def close(self) -> None:
        with contextlib.suppress(RuntimeError):  # Schleife bereits beendet
            self._loop.call_soon_threadsafe(self._task.cancel)
        self._thread.join(5)
