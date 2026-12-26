"""Защита контура эксперимента от сетевых обращений вне компьютера."""

import sys


def local_only():
    def guard(event, args):
        if event in ("socket.getaddrinfo", "socket.connect", "socket.sendto"):
            host = args[0] if event == "socket.getaddrinfo" else args[1][0]
            if host not in ("127.0.0.1", "::1", "localhost"):
                raise PermissionError(
                    "Внешнее подключение запрещено в локальном режиме"
                )

    sys.addaudithook(guard)
