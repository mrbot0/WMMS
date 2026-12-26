"""Protected installation: scheduled actions run as SYSTEM, so the code they load
must live where standard users cannot change it (e.g. C:\\Program Files)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Dict, Mapping

from . import swap

PROGRAM_FILES = swap.FILES
PACKAGE = swap.PACKAGE
DATA = "dati"
DATA_SKIP = (".lock", ".tmp")
ADMINISTRATORS_SID = "*S-1-5-32-544"


def default_target(environ: Mapping[str, str]) -> Path:
    return Path(environ.get("ProgramFiles") or r"C:\Program Files") / "WindowsMaintenanceManager"


def copy_program(source: Path, target: Path) -> Dict[str, object]:
    """Copies the program into `target`. Existing data in the target is never overwritten."""
    sorgente, destinazione = Path(source).resolve(), Path(target).resolve()
    if destinazione == sorgente or sorgente in destinazione.parents:
        raise ValueError("Choose an installation folder outside the current program folder.")
    destinazione.mkdir(parents=True, exist_ok=True)
    # As a whole or not at all: removed modules do not linger, and a copy cut off halfway puts the old program back.
    swap.replace(sorgente, destinazione)
    swap.forget(destinazione)
    dati_copiati = False
    if not (destinazione / DATA / "wmm.db").exists() and (sorgente / DATA).is_dir():
        (destinazione / DATA).mkdir(exist_ok=True)
        for file in (sorgente / DATA).iterdir():
            if file.is_file() and not file.name.endswith(DATA_SKIP):
                shutil.copy2(file, destinazione / DATA / file.name)
        dati_copiati = True
    return {"target": str(destinazione), "data_copied": dati_copiati}


def harden(target: Path) -> bool:
    """Gives ownership to Administrators and restores the inherited (admin-only write) ACL."""
    esiti = [
        subprocess.run(["icacls", str(target), "/setowner", ADMINISTRATORS_SID, "/T", "/C", "/Q"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL).returncode,
        subprocess.run(["icacls", str(target), "/reset", "/T", "/C", "/Q"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL).returncode,
    ]
    return all(codice == 0 for codice in esiti)


