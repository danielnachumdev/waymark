"""Find a free loopback TCP port for an isolated screenshot stack."""

import socket


class PortPicker:
    def free(self, start: int) -> int:
        port = start
        while port < start + 200:
            if self._available(port):
                return port
            port += 1
        raise SystemExit(f"no free port near {start}")

    def _available(self, port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                return False
        return True
