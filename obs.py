import base64
import hashlib
import io
import json
import os
import select
import socket
import sys
import threading
import time

import bindings
from link import State
from skin import Renderer

PORT = 28471
PAGE = os.path.join(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)),
                    "obs.html")
ORIGINS = ("http://absolute", "file://")
AFTER_WINDOW = .001
PAUSE = .002
LARGEST = 4096


class Server(threading.Thread):

    def __init__(self, latest, port=PORT):
        super().__init__(daemon=True)
        self.latest = latest
        self.look = None
        self.fill = "transparent"
        with open(PAGE, "rb") as file:
            self.page = hashlib.sha1(file.read()).hexdigest()
        self.pages = ()
        self.lock = threading.Lock()
        self.closed = False
        self.listener = socket.socket()
        try:
            self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self.listener.bind(("127.0.0.1", port))
            self.listener.listen()
        except OSError:
            self.listener.close()
            raise

    def news(self):
        for page in self.pages:
            page.set()

    def close(self):
        self.closed = True
        self.listener.close()
        self.news()

    def run(self):
        while not self.closed:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                if self.closed:
                    return
                time.sleep(.1)
                continue
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        page = threading.Event()
        page.set()
        with connection:
            try:
                connection.settimeout(5)
                size = self._greet(connection)
                if not size:
                    return
                connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                with self.lock:
                    self.pages += (page,)
                self._show(connection, page, size)
            except (OSError, ValueError):
                pass
            finally:
                with self.lock:
                    self.pages = tuple(p for p in self.pages if p is not page)

    @staticmethod
    def _greet(connection):
        request = b""
        while b"\r\n\r\n" not in request:
            more = connection.recv(4096)
            if not more or len(request) > 16384:
                return None
            request += more
        first, *lines = request.decode("latin-1").split("\r\n\r\n")[0].split("\r\n")
        headers = {name.strip().lower(): value.strip() for name, _, value in (line.partition(":") for line in lines)}
        key = headers.get("sec-websocket-key")
        if not key or headers.get("origin") not in ORIGINS:
            connection.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return None
        width, height = (min(LARGEST, max(1, int(n))) for n in first.split()[1].strip("/").split("x"))
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        connection.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                            f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        return width, height

    def _show(self, connection, page, space):
        look = renderer = sent = fill = None
        self._send(connection, {"page": self.page})
        while True:
            if not page.wait(1):
                self._send(connection, {})
            time.sleep(AFTER_WINDOW)
            page.clear()
            if self.closed or select.select([connection], [], [], 0)[0]:
                return
            if self.look is not look:
                look = self.look
                skin, background, mapping = look
                renderer, sent = Renderer(skin, background), None
                size = renderer.fit(*space)
                base, pictures = renderer.pictures(size)
                number = {key: i for i, key in enumerate(pictures, 1)}
                self._send(connection, {"size": base.size, "images": [self._png(i) for i in (base, *pictures.values())]})
            if self.fill != fill:
                fill = self.fill
                self._send(connection, {"fill": fill})
            state = self.latest() or State()
            layout = renderer.layout({name: bindings.resolve(source, state) for name, source in mapping.items()}, size)
            if layout != sent:
                sent = layout
                self._send(connection, {"parts": [(number[key], x, y, box) for key, box, (x, y) in layout]})
                time.sleep(PAUSE)

    @staticmethod
    def _png(image):
        file = io.BytesIO()
        image.save(file, "PNG", compress_level=1)
        return "data:image/png;base64," + base64.b64encode(file.getvalue()).decode()

    @staticmethod
    def _send(connection, message):
        data = json.dumps(message, separators=(",", ":")).encode()
        n = len(data)
        head = (bytes((0x81, n)) if n < 126 else b"\x81\x7e" + n.to_bytes(2, "big") if n < 65536
                else b"\x81\x7f" + n.to_bytes(8, "big"))
        connection.sendall(head + data)
