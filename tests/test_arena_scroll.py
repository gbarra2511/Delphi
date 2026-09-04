import shutil
import subprocess
from pathlib import Path

import pytest


RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "frontend" / "scripts" / "verificar-auto-scroll-arena.ts"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nao instalado")
def test_auto_scroll_da_arena_respeita_o_scroll_manual():
    proc = subprocess.run(
        ["node", "--experimental-strip-types", str(SCRIPT)],
        cwd=RAIZ / "frontend",
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
