"""A geometria da sala do juri, executada de verdade.

## Por que um teste Python roda um script TypeScript

Porque o frontend nao tem runner de teste, e a alternativa era nao verificar. A
regra do projeto para logica pura de tela ja existia — a matematica sai do
componente e ganha um script que a executa, como `campoDeBootstrap` — e o que
faltava era o script RODAR sozinho. Verificacao que ninguem executa nao vale
nada, e o `pytest` e quem roda em todo commit.

O Node 22+ tira os tipos nativamente (`--experimental-strip-types`), entao nao ha
passo de build nem dependencia nova: o mesmo arquivo `.ts` que a tela importa e o
que o script executa. Duas copias da geometria — uma para a tela e uma para o
teste — divergiriam, e a que divergisse seria a que ninguem olha.

## O que este teste NAO faz

Nao olha o desenho. Ele executa as asserções numericas do script; a composicao
em si se confere renderizando o SVG e olhando, e foi assim que os tres defeitos
da primeira versao apareceram — espaco morto embaixo, linhas do tamanho de
tracinhos, e recuo circular num no retangular. Nenhum dos tres era pegavel por
asserção antes de alguem ter visto o problema.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "frontend" / "scripts" / "verificar-conclave.ts"


def test_o_script_da_geometria_existe():
    """Guarda contra o teste passar porque o script sumiu."""
    assert SCRIPT.is_file(), f"{SCRIPT} nao existe"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nao instalado")
def test_a_geometria_do_conclave_se_sustenta(tmp_path):
    """Roda as asserções do script, e escreve o SVG para quem quiser olhar.

    A saida do processo entra na mensagem de falha inteira: cada asserção do
    script diz O QUE quebrou e POR QUE aquilo importa, e truncar isso devolveria
    um "exit code 1" que nao ajuda ninguem.
    """
    svg = tmp_path / "conclave.svg"
    proc = subprocess.run(
        [
            "node",
            "--experimental-strip-types",
            str(SCRIPT),
            "--svg",
            str(svg),
        ],
        capture_output=True,
        text=True,
        cwd=RAIZ / "frontend",
        timeout=60,
    )

    if "--experimental-strip-types" in proc.stderr and proc.returncode != 0 and not svg.exists():
        # Node antigo demais para tirar tipos. Melhor dizer isso que falhar como
        # se a geometria estivesse errada.
        pytest.skip(f"este Node nao executa TypeScript: {proc.stderr.strip()[:200]}")

    assert proc.returncode == 0, (
        "a geometria do conclave falhou:\n"
        f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    )
    assert svg.exists(), "o script nao escreveu o SVG pedido"
    conteudo = svg.read_text(encoding="utf-8")
    assert "<line" in conteudo and "<circle" in conteudo
    assert "NaN" not in conteudo, (
        "coordenada NaN no SVG. O navegador ignora em silencio: o elemento "
        "simplesmente nao aparece, sem erro em lugar nenhum."
    )
