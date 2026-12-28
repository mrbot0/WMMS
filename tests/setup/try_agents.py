"""Tries the agents (2.27, a team of twenty since 2.28) for real on a throwaway Windows: the job "setup" of .github/workflows/tests.yml.
Error reports and old logs made on purpose, a question in the chat, a round that deletes them by itself, a proposal approved
that changes the registry, and its undo. It changes the PC it runs on, so it refuses to run anywhere else."""
import json
import os
import sys
import tempfile
import time
import winreg
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import wmm  # noqa: E402,F401  (puts the suite folder on the path)
from wmm.agent import jobs  # noqa: E402
from wmm.agent.agents import AGENTS, chat, observe, research, state, supervisor  # noqa: E402
from wmm.server import api  # noqa: E402

REPORTS = Path(os.environ["ProgramData"]) / "Microsoft" / "Windows" / "WER" / "ReportArchive" / "WMM-trial"
LOGS = Path(os.environ["SystemRoot"]) / "Logs" / "CBS"
LLMNR = r"SOFTWARE\Policies\Microsoft\Windows NT\DNSClient"
bad = 0


def check(ok, what: str) -> None:
    global bad
    bad += not ok
    print(f"  [{' OK ' if ok else 'FAIL'}] {what}", flush=True)


def llmnr():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, LLMNR) as chiave:
            return winreg.QueryValueEx(chiave, "EnableMulticast")[0]
    except OSError:
        return None


def fill(file: Path, megabytes: int) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(os.urandom(1024 ** 2) * megabytes)
    os.utime(file, (time.time() - 30 * 86400,) * 2)
    return file


def converse(agente) -> None:
    """Three messages to the team. They change nothing while the agents only propose: tests/test_v228.py sends them too, so that
    this script does not fall behind the program between one run on GitHub and the next."""
    for domanda, attesa in (("Quanto spazio è rimasto su C:?", "check"), ("Elimina le segnalazioni errori", "card"), ("Ricordati che questo PC è una prova", "text")):
        agente.chats.send("local", "team", domanda, "it", chat.Rights(lambda a: True), wait=True)
        risposta = agente.chats.view("local", "team")["messages"][-1]
        tipi = [b["kind"] for b in risposta["content"]["blocks"]] + (["card"] if risposta["content"]["cards"] else [])
        print("  ", risposta["agent"], json.dumps(risposta["content"], ensure_ascii=False)[:600])
        check(attesa in tipi, f"{domanda} -> {attesa}")
    check(any("prova" in n["answer"] for n in agente.chats.notes.items()), "what it was told is in the notes")


def main() -> int:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("Only on a GitHub runner: this script lets the agents change the PC it runs on.")
        return 2
    rapporto, registro = fill(REPORTS / "Report.wer", 150), fill(LOGS / "CbsPersist_wmm_trial.log", 150)
    dati = Path(tempfile.mkdtemp())
    agente = api.Agent(dati, preview=False, admin=True)
    print("Now on this PC:", json.dumps(observe.conditions()))
    calmo = {c: False for c in observe.conditions()}
    with mock.patch.object(observe, "conditions", lambda: dict(calmo)):  # nobody sits here, and Windows Update never rests on a new runner
        print("\n1. A round where every agent only proposes")
        for a in AGENTS:
            state.set_mode(dati, a, "propose")
        state.set_on(dati, True)
        esito = agente.agents.look("manual")
        print("  ", json.dumps(esito))
        check(esito["status"] == "ok" and not esito.get("error"), "the round ends well")
        check(not esito["done"] and rapporto.exists() and registro.exists(), "nothing changes without a yes")
        vista = agente.agents.view()
        aperte = {p["action_id"]: p for p in vista["waiting"] + vista["postponed"]}
        for p in aperte.values():
            print(f"   {p['action_id']}: {p['why']} {p['held']}")
        check({"storage.wer", "storage.windows_logs", "security.disable_llmnr"} <= set(aperte), "the agents see the reports, the logs and the settings")

        print("\n2. A question and an order in the chat, without a model")
        converse(agente)
        check(rapporto.exists(), "an order waits for a yes while the agent only proposes")
        try:  # the two sites are not ours: what they answer is shown, and only a wrong shape is a problem
            trovati = research.search(dati, "Windows Update errore 0x80070005", "it")
            print("  ", json.dumps(trovati, ensure_ascii=False)[:600])
            check(all(t["url"].startswith(("https://learn.microsoft.com/", "https://superuser.com/")) and t["text"] for t in trovati), "what it finds comes from the two sites")
        except research.ResearchError as errore:
            print("   no answer from the sites:", errore)

        print("\n3. The agents of the space and of the cleaning may do the safe things")
        for a in ("space", "cleanup"):
            state.set_mode(dati, a, "safe")
        esito = agente.agents.look("manual", ["space", "cleanup"])
        print("  ", json.dumps(esito))
        fatte = {f["action_id"]: f for f in esito["done"]}
        check({"storage.wer", "storage.windows_logs"} <= set(fatte), "it deletes the reports and the old logs by itself")
        check(set(fatte) <= set(supervisor.alone("space")) | set(supervisor.alone("cleanup")) and not esito["failed"], "and nothing that must ask")
        check(not rapporto.exists() and not registro.exists(), "the files are gone")
        check(sum(f["bytes_freed"] for f in fatte.values()) >= 250 * 1024 ** 2, "the space it says is the one it freed")

        print("\n4. A yes, and its undo")
        prima = llmnr()
        p = next((p for p in agente.agents.view()["waiting"] if p["action_id"] == "security.disable_llmnr"), None)
        check(p is not None, "the proposal is still there")
        if p:
            # This Windows is a Server: it has no restore points, and without one nothing that is not safe starts.
            with mock.patch.object(jobs.op, "punto_ripristino", return_value=jobs.Esito(jobs.Stato.OK, "Pretended: Windows Server has none.")):
                job = agente.agents.approve(p["id"], lambda a: agente.start_run([a], True, origin="agent"), "trial")
                fine = time.time() + 180
                while agente.jobs.status(job)["active"] and time.time() < fine:
                    time.sleep(0.5)
            stato = agente.jobs.status(job)
            print("  ", json.dumps(stato.get("results")))
            check(llmnr() == 0, f"the setting is changed ({prima} -> {llmnr()})")
            fatta = next((x for x in agente.agents.view()["today"] if x["action_id"] == "security.disable_llmnr"), {})
            check(fatta.get("decided_by") == "trial" and fatta.get("state") == "done", "the page says who decided")
            corsa = next(r for r in agente.history(None, 50)["runs"] if r["action_id"] == "security.disable_llmnr")
            check((corsa.get("agent") or {}).get("agent") == "access", "the history says for which agent")
            agente.jobs.undo_run(corsa["id"])
            check(llmnr() == prima, f"the undo puts back exactly what there was ({llmnr()})")
            agente.agents.look("manual", ["access"])
            vista = agente.agents.view()
            check(all(x["action_id"] != "security.disable_llmnr" for x in vista["waiting"] + vista["postponed"]), "what was taken back is not proposed again")

        print("\n5. Stop")
        agente.agents.stop()
        check(agente.agents.tick() is None and not agente.agents.view()["on"], "nothing starts any more")
    print(f"\n{bad} problems" if bad else "\nEverything as expected.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
