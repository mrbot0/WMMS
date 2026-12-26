"""Tests of the safe update (2.18): the program is replaced as a whole or not at all, and a version that does not start
gives the place back to the previous one, databases included. The programs are small but real: they start and answer."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import wmm
from wmm import swap
from wmm.agent import updater

SERVER = '''import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
{prima}
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        dati = json.dumps({{"version": "{versione}"}}).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(dati)
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), H).serve_forever()
'''


def programma(cartella: Path, versione: str, prima: str = "", risponde: str = "") -> Path:
    (cartella / "wmm").mkdir(parents=True)
    (cartella / "wmm" / "__init__.py").write_text(f'VERSION = "{versione}"\n', encoding="utf-8")
    (cartella / "wmm" / f"only_{versione.replace('.', '_')}.py").write_text("", encoding="utf-8")
    (cartella / "wmm.py").write_text(SERVER.format(versione=risponde or versione, prima=prima), encoding="utf-8")
    (cartella / "ottimizza_pc.py").write_text(versione, encoding="utf-8")
    (cartella / "start_wmm.bat").write_text(versione, encoding="utf-8")
    return cartella


def versione_in(cartella: Path) -> tuple:
    return ((cartella / "wmm" / "__init__.py").read_text(encoding="utf-8").split('"')[1], (cartella / "ottimizza_pc.py").read_text(encoding="utf-8"),
            sorted(p.name for p in (cartella / "wmm").glob("only_*")))


def libera() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.target = programma(self.base / "installed", "1.0.0")
        self.dati = self.target / "dati"
        self.dati.mkdir()
        (self.dati / "wmm.db").write_text("history", encoding="utf-8")


class Replace(Base):
    def test_the_whole_program_changes_and_can_come_back(self):
        swap.replace(programma(self.base / "new", "2.0.0"), self.target)
        self.assertEqual(versione_in(self.target), ("2.0.0", "2.0.0", ["only_2_0_0.py"]))
        self.assertTrue(swap.undo(self.target))
        self.assertEqual(versione_in(self.target), ("1.0.0", "1.0.0", ["only_1_0_0.py"]))
        self.assertFalse(swap.undo(self.target))
        self.assertEqual(sorted(p.name for p in self.target.iterdir()), ["dati", "ottimizza_pc.py", "start_wmm.bat", "wmm", "wmm.py"])

    def test_a_copy_cut_off_leaves_the_old_program(self):
        nuova = programma(self.base / "new", "2.0.0")
        vero = os.replace

        def rotto(a, b):
            if Path(a).name == swap.NEW:
                raise PermissionError("in use")
            return vero(a, b)
        with mock.patch.object(swap.os, "replace", side_effect=rotto), self.assertRaises(swap.SwapError):
            swap.replace(nuova, self.target, wait=0.1)
        self.assertEqual(versione_in(self.target), ("1.0.0", "1.0.0", ["only_1_0_0.py"]))
        self.assertFalse((self.target / swap.NEW).exists())

    def test_an_incomplete_version_is_refused(self):
        nuova = programma(self.base / "new", "2.0.0")
        (nuova / "wmm.py").unlink()
        with self.assertRaises(swap.SwapError):
            swap.replace(nuova, self.target)
        self.assertEqual(versione_in(self.target)[0], "1.0.0")

    def test_a_swap_interrupted_by_a_power_cut_is_put_right(self):
        os.replace(self.target / "wmm", self.target / swap.OLD)  # the PC went off between the two renames
        swap.replace(programma(self.base / "new", "2.0.0"), self.target)
        swap.undo(self.target)
        self.assertEqual(versione_in(self.target)[0], "1.0.0")

    def test_databases_come_back_as_they_were(self):
        copia = self.base / "copy"
        self.assertEqual(swap.copy_databases(self.dati, copia), ["wmm.db"])
        (self.dati / "wmm.db").write_text("changed by the new version", encoding="utf-8")
        (self.dati / "wmm.db-wal").write_text("log", encoding="utf-8")
        swap.restore_databases(self.dati, copia)
        self.assertEqual((self.dati / "wmm.db").read_text(encoding="utf-8"), "history")
        self.assertFalse((self.dati / "wmm.db-wal").exists())  # a log of the new version would spoil the old database


class Permissions(Base):
    def test_the_folder_of_the_private_key_keeps_its_own(self):
        (self.dati / "tls").mkdir()
        (self.dati / "tls" / "server.key").write_text("key", encoding="utf-8")
        (self.dati / "tools").mkdir()
        with mock.patch.object(swap.subprocess, "run", return_value=mock.Mock(returncode=0)) as corre:
            self.assertTrue(swap.protect(self.target))
        comandi = [c.args[0] for c in corre.call_args_list]
        self.assertFalse([c for c in comandi if "tls" in c[1].lower()])
        self.assertEqual({Path(c[1]).name for c in comandi if "/T" in c}, {"wmm", "wmm.db", "tools"})  # never the whole folder, or the whole data
        self.assertIn([str(self.target), "/reset"], [c[1:3] for c in comandi])

    @unittest.skipUnless(os.name == "nt", "Windows permissions")
    def test_for_real(self):
        def voci(p):
            return subprocess.run(["icacls", str(p)], capture_output=True, text=True).stdout
        from wmm.agent import acl
        tls = self.dati / "tls"
        tls.mkdir()
        (tls / "server.key").write_text("key", encoding="utf-8")
        self.assertTrue(acl.restrict(tls))
        prima = voci(tls / "server.key")
        swap.protect(self.target)  # the owner may be refused to a standard user; the permissions are what matters here
        self.assertEqual(voci(tls / "server.key"), prima)
        self.assertIn("(I)", voci(self.target / "wmm" / "__init__.py"))


class RealUpdate(Base):
    """The plan carried out for real: processes that start, answer, or do not."""

    def piano(self, nuova: Path, versione: str) -> dict:
        lavoro = self.dati / "updates" / "run"
        lavoro.mkdir(parents=True, exist_ok=True)
        porta = libera()
        return {"target": str(self.target), "source": str(nuova), "data_dir": str(self.dati), "work": str(lavoro), "previous": str(self.dati / "updates" / "previous"),
                "result": str(self.dati / "updates" / "result.json"), "from": "1.0.0", "version": versione, "pid": 999999, "port": porta,
                "python": sys.executable, "args": ["--hidden", "--port", str(porta)], "task": ""}

    def esegui(self, nuova: Path, versione: str, secondi: float = 20) -> tuple:
        piano = self.piano(nuova, versione)
        console = swap.Console(piano)
        self.addCleanup(console.stop)
        return swap.run(piano, console, seconds=secondi), piano, console

    def test_the_new_version_answers(self):
        esito, piano, _ = self.esegui(programma(self.base / "new", "2.0.0"), "2.0.0")
        self.assertEqual((esito["status"], esito["reason"]), ("done", ""))
        self.assertEqual(swap.answering(piano["port"]), "2.0.0")
        self.assertEqual(versione_in(self.target)[0], "2.0.0")
        self.assertEqual(versione_in(self.dati / "updates" / "previous")[0], "1.0.0")
        self.assertEqual(updater.previous(self.dati)["version"], "1.0.0")
        # And back: from a copy, because the swap then keeps the current version in the same folder.
        cartella, versione = updater.go_back(self.dati)
        self.assertEqual((versione, versione_in(cartella)[0]), ("1.0.0", "1.0.0"))

    def test_a_version_that_closes_at_once_is_undone(self):
        guasta = programma(self.base / "new", "2.0.0", prima='open("dati/wmm.db", "w").write("spoiled"); raise SystemExit(3)')
        esito, piano, console = self.esegui(guasta, "2.0.0")
        self.assertEqual(esito["status"], "rolled_back")
        self.assertIn("closed right after starting (code 3)", esito["reason"])
        self.assertEqual(versione_in(self.target), ("1.0.0", "1.0.0", ["only_1_0_0.py"]))
        self.assertEqual((self.dati / "wmm.db").read_text(encoding="utf-8"), "history")
        self.assertEqual(console.ready("1.0.0", 20), "")  # the old version is running again
        self.assertIsNone(updater.previous(self.dati))

    def test_a_version_that_does_not_answer_or_answers_wrong_is_undone(self):
        muta = programma(self.base / "mute", "2.0.0", prima="import time; time.sleep(60)")
        self.assertIn("did not answer in time", self.esegui(muta, "2.0.0", 3)[0]["reason"])
        altra = programma(self.base / "other", "2.0.0", risponde="1.5.0")
        self.assertIn("version 1.5.0 answered instead", self.esegui(altra, "2.0.0", 5)[0]["reason"])
        self.assertEqual(versione_in(self.target)[0], "1.0.0")

    def test_another_program_on_the_port_is_not_the_new_version(self):
        impostore = programma(self.base / "impostor", "2.0.0")
        piano = self.piano(programma(self.base / "new", "2.0.0", prima="import time; time.sleep(60)"), "2.0.0")
        altro = subprocess.Popen([sys.executable, "wmm.py", "--port", str(piano["port"])], cwd=impostore, creationflags=swap.CREATE_NO_WINDOW)
        self.addCleanup(altro.wait)
        self.addCleanup(altro.kill)
        console = swap.Console(piano)
        self.addCleanup(console.stop)
        esito = swap.run(piano, console, seconds=30)
        self.assertEqual((esito["status"], "another program answered" in esito["reason"]), ("rolled_back", True))

    def test_permissions_are_restored_or_the_update_is_undone(self):
        piano = dict(self.piano(programma(self.base / "new", "2.0.0"), "2.0.0"), protect=True)
        console = swap.Console(piano)
        self.addCleanup(console.stop)
        with mock.patch.object(swap, "protect", return_value=False) as protegge:
            esito = swap.run(piano, console, seconds=10)
        self.assertEqual((esito["status"], versione_in(self.target)[0]), ("rolled_back", "1.0.0"))
        self.assertEqual(protegge.call_count, 2)  # on the new version, and again on the one that came back

    def test_a_console_that_does_not_close_changes_nothing(self):
        piano = self.piano(programma(self.base / "new", "2.0.0"), "2.0.0")
        self.assertEqual(swap.run(piano, closed=lambda pid: False)["status"], "not_started")
        self.assertEqual(versione_in(self.target)[0], "1.0.0")

    def test_waiting_for_a_real_process(self):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
        self.assertFalse(swap.wait_closed(p.pid, 0.2))
        self.assertTrue(swap.wait_closed(p.pid, 20))
        p.wait()

    def test_the_outcome_is_always_written(self):
        file = self.base / "plan.json"
        file.write_text(json.dumps(self.piano(self.base / "missing", "2.0.0")), encoding="utf-8")
        with mock.patch.object(swap, "run", side_effect=RuntimeError("boom")):
            self.assertEqual(swap.main([str(file)]), 1)
        self.assertEqual(updater.last_result(self.dati)["status"], "failed")


class Launch(Base):
    def test_restart_keeps_the_options_and_never_writes_the_key(self):
        self.assertEqual(updater.restart_arguments(["--auto-install", "--hidden", "--port", "9000", "--no-browser"], 8765),
                         ["--hidden", "--port", "8765", "--no-browser", "--wait-port"])
        lanciati = []
        avvia = lambda *argv: updater.launch(self.base / "new", "9.9.9", self.dati, 8765, argv, self.target, lambda c, **k: lanciati.append((c, k)))  # noqa: E731
        self.assertEqual(avvia("--background")["next_key"], "")  # its task cannot receive a key: the page connects again
        self.assertTrue(json.loads((self.dati / "updates" / "run" / "plan.json").read_text(encoding="utf-8"))["task"])
        lanciati.clear()
        chiave = avvia("--hidden")["next_key"]
        self.assertRegex(chiave, r"^[0-9a-f]{32}$")
        self.assertNotEqual(chiave, avvia("--hidden")["next_key"])  # a new key every time
        comando, opzioni = lanciati[0]
        self.assertEqual(Path(comando[2]).name, "swap.py")  # a copy outside the package that is about to be replaced
        self.assertNotIn(self.target / "wmm", Path(comando[2]).parents)
        self.assertEqual(opzioni["env"]["WMM_NEXT_KEY"], chiave)
        testo = (self.dati / "updates" / "run" / "plan.json").read_text(encoding="utf-8")
        self.assertNotIn(lanciati[1][1]["env"]["WMM_NEXT_KEY"], testo)
        self.assertFalse(json.loads(testo)["protect"])  # only the copy in Program Files

    def test_the_trial_loads_the_new_version_first(self):
        radice = Path(swap.__file__).resolve().parent.parent
        updater.trial(radice, wmm.VERSION)
        with self.assertRaises(updater.UpdateError):
            updater.trial(radice, "9.9.9")
        rotta = self.base / "broken"
        shutil.copytree(self.target / "wmm", rotta / "wmm")
        with self.assertRaisesRegex(updater.UpdateError, "Nothing was changed"):
            updater.trial(rotta, "1.0.0")

    def test_the_project_folder_is_not_updated_from_the_console(self):
        self.assertEqual(updater.refusal(self.target), "")
        (self.target / ".git").mkdir()
        self.assertIn("project folder", updater.refusal(self.target))


if __name__ == "__main__":
    unittest.main()
