"""2.16: remote desktop through the central server of LMM (the PC joins its own RDP to the relay)."""
import json
import socket
import threading
import unittest

from wmm.agent import central


def server(handle):
    srv = socket.create_server(("127.0.0.1", 0))

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=handle, args=(conn,), daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()
    return srv


def rdp(conn):
    """A stand-in for the Remote Desktop service on 127.0.0.1:3389: it answers what it gets."""
    with conn:
        while data := conn.recv(4096):
            conn.sendall(b"rdp:" + data)


class RemoteDesktop(unittest.TestCase):
    def test_only_at_the_level_everything(self):
        self.assertIsNone(central.allowed_job("all", {"kind": "remote_desktop", "payload": {}}))
        self.assertIn("everything", central.allowed_job("safe", {"kind": "remote_desktop", "payload": {}}))

    def test_refused_without_rdp(self):
        client = central.Client(".", lambda j: {}, lambda: {}, "PC", "M", "2.16.0")
        d = {"server": "127.0.0.1", "fingerprint": "AB"}
        self.assertIn("RDP only", client._remote(d, {"protocol": "vnc"})["result"]["error"])
        self.assertIn("Remote Desktop is off", client._remote(d, {"protocol": "rdp"}, enabled=lambda: False)["result"]["error"])

    def test_the_session_reaches_the_rdp_of_this_pc(self):
        seen = {}
        technician = {}

        def relay(conn):
            hello = b""
            while not hello.endswith(b"\n"):
                hello += conn.recv(256)
            seen.update(json.loads(hello))
            ok = seen["token"] == "t" * 30
            conn.sendall(b'{"ok": true}\n' if ok else b'{"ok": false}\n')
            if ok:
                conn.sendall(b"hello")
                technician["answer"] = conn.recv(100)
            conn.close()
        desktop, relay_srv = server(rdp), server(relay)
        self.addCleanup(desktop.close)
        self.addCleanup(relay_srv.close)
        plain = lambda host, port, fp: socket.create_connection((host, port), timeout=30)  # noqa: E731
        client = central.Client(".", lambda j: {}, lambda: {}, "PC", "M", "2.16.0")
        d = {"server": "127.0.0.1", "fingerprint": "AB"}
        payload = {"protocol": "rdp", "session": "r" + "0" * 16, "token": "t" * 30, "minutes": 30,
                   "relay_port": relay_srv.getsockname()[1]}
        result = central.connect_remote("127.0.0.1", payload["relay_port"], "AB", payload["session"], payload["token"],
                                        30, local_port=desktop.getsockname()[1], opener=plain)
        result.join(timeout=30)  # a busy CI runner can be slow to schedule the threads
        self.assertEqual(seen["session"], payload["session"])
        self.assertEqual(technician["answer"], b"rdp:hello")
        bad = client._remote(d, dict(payload, token="x" * 30), enabled=lambda: True, opener=plain)
        self.assertEqual(bad["status"], "error")  # the relay refused it (or nothing answers on 3389 here)


if __name__ == "__main__":
    unittest.main()
