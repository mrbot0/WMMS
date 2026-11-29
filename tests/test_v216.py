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
        desktop = server(rdp)
        self.addCleanup(desktop.close)
        relay, pc_end = socket.socketpair()  # the relay of the centre: one end of a pair, no accept thread needed
        self.addCleanup(relay.close)
        relay.settimeout(30)
        pc_end.settimeout(30)
        relay.sendall(b'{"ok": true}\n')
        session, token = "r" + "0" * 16, "t" * 30
        result = central.connect_remote("127.0.0.1", 8771, "AB", session, token, 30,
                                        local_port=desktop.getsockname()[1], opener=lambda host, port, fp: pc_end)
        hello = b""
        while not hello.endswith(b"\n"):
            hello += relay.recv(256)
        self.assertEqual(json.loads(hello), {"session": session, "token": token})
        relay.sendall(b"hello")
        self.assertEqual(relay.recv(100), b"rdp:hello")  # the technician reaches the RDP of this PC
        relay.close()
        result.join(timeout=30)

    def test_a_refused_session_closes_everything(self):
        desktop = server(rdp)
        self.addCleanup(desktop.close)
        relay, pc_end = socket.socketpair()
        self.addCleanup(relay.close)
        pc_end.settimeout(30)
        relay.sendall(b'{"ok": false}\n')
        with self.assertRaises(central.CentralError):
            central.connect_remote("127.0.0.1", 8771, "AB", "r" + "0" * 16, "x" * 30, 30,
                                   local_port=desktop.getsockname()[1], opener=lambda host, port, fp: pc_end)


if __name__ == "__main__":
    unittest.main()
