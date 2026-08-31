"""A camada de instrucao para agentes nao pode envelhecer em silencio.

`.claude/skills/rodar-delphi/SKILL.md` ensina um agente a operar o Delphi para
alguem que nao sabe subir a plataforma. Ela cita comando, flag, porta e simbolo —
e documento que cita codigo apodrece **sem sintoma**: nada quebra, o agente
apenas passa a dar instrucao errada com a mesma confianca.

O risco aqui e maior que num README. Um humano que le "use --run <id>" tenta,
falha e desconfia do texto. Um agente tenta, falha, e **tenta de novo com mais
convicao** — ou pior, contorna de um jeito que gasta dinheiro.

Este arquivo amarra a skill ao codigo nos pontos em que ela e ESPECIFICA.
"""

from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SKILL = RAIZ / ".claude" / "skills" / "rodar-delphi" / "SKILL.md"


def _skill() -> str:
    return SKILL.read_text(encoding="utf-8")


def test_a_skill_existe_e_tem_frontmatter_com_gatilho():
    """Sem `description`, a skill nao e escolhida — ela nunca roda.

    O harness decide se carrega a skill lendo a `description`. Uma boa demais
    ("instrucoes do Delphi") nao casa com "nao consigo subir isso"; a que vale
    lista os SINTOMAS que a pessoa relata.
    """
    assert SKILL.is_file(), f"a skill sumiu de {SKILL.relative_to(RAIZ)}"
    texto = _skill()
    assert texto.startswith("---\n"), "falta o frontmatter YAML"
    cabeca = texto.split("---")[1]
    assert "name: rodar-delphi" in cabeca
    assert "description:" in cabeca
    assert "não funciona" in cabeca, (
        "a descricao precisa casar com o que a PESSOA diz, e nao so com o nome "
        "da ferramenta"
    )


def test_os_simbolos_do_doctor_na_skill_sao_os_do_CLI():
    """A skill ensina a ler `x`, `?` e `!`. Se o CLI trocar, ela mente.

    E a mentira e caras: `?` significa "decisao do usuario, nao escolha sozinho".
    Um agente que le o simbolo errado passa `--allow-uncontaminated` por conta
    propria, e o run sai marcado como exploratorio sem ninguem ter decidido.
    """
    cli = (RAIZ / "src/delphi_app/cli.py").read_text(encoding="utf-8")
    inicio = cli.index("_SIMBOLO = ")
    linha = cli[inicio : cli.index("\n", inicio)]

    texto = _skill()
    for gravidade, simbolo in (("impede", "x"), ("decida", "?"), ("avisa", "!")):
        assert f'"{gravidade}": "{simbolo}"' in linha, (
            f"o CLI trocou o simbolo de `{gravidade}`; a skill ainda ensina "
            f"`{simbolo}`"
        )
        assert f"| `{simbolo}` |" in texto, f"a skill nao explica `{simbolo}`"


def test_os_formatos_de_export_na_skill_sao_os_QUE_EXISTEM():
    """`--as` com valor que nao existe falha, e o agente nao sabe por que.

    A fonte e `delphi.export.FORMATS` — o CLI faz `choices=list(FORMATS)`, entao
    procurar as strings no `cli.py` nao acharia nada. A primeira versao deste
    teste fazia isso e falhou por olhar no lugar errado, nao por defeito.
    """
    from delphi.export import FORMATS

    texto = _skill()
    for fmt in FORMATS:
        assert fmt in texto, (
            f"`--as {fmt}` existe no CLI e a skill nao o menciona"
        )
    # E o contrario: a skill nao pode ensinar formato que sumiu.
    for prometido in ("preference", "sft", "kto"):
        assert prometido in FORMATS, (
            f"a skill ensina `--as {prometido}`, que o CLI nao aceita mais"
        )


def test_a_skill_avisa_que_o_RUN_e_caminho_e_nao_id():
    """A tela imprime `<run-id>` e o CLI quer um caminho.

    E a primeira pedra em que todo mundo tropeca — inclusive eu tropecei, mesmo
    conhecendo o codigo. `_open_run` faz `RunStore.open(Path(caminho))`.
    """
    loja = (RAIZ / "src/delphi_app/cli.py").read_text(encoding="utf-8")
    assert "RunStore.open(Path(caminho))" in loja, (
        "`--run` deixou de ser caminho; a skill precisa ser corrigida"
    )
    texto = _skill()
    assert "CAMINHO, não um id" in texto or "caminho, não um id" in texto


def test_a_skill_declara_que_o_BANCO_e_opcional():
    """A regra mais facil de um agente violar por bom senso equivocado.

    Ele ve `DELPHI_DATABASE_URL` no `.env.example` e conclui que e requisito —
    e ai manda alguem instalar Docker para abrir a Arena. O `AGENTS.md` chama
    isso de "bug a nao consertar".
    """
    texto = _skill()
    assert "OPCIONAL" in texto or "opcional" in texto
    assert "Nunca" in texto and "pré-requisito" in texto, (
        "a skill precisa PROIBIR tratar banco como pre-requisito, nao apenas "
        "mencionar que e opcional"
    )


def test_a_skill_poe_o_CUSTO_antes_de_qualquer_comando_que_gasta():
    """O risco que so um agente cria: entusiasmo com o dinheiro alheio.

    Um agente prestativo roda a bateria "para ajudar" e queima milhares de
    chamadas pagas. A regra do custo tem de vir ANTES do primeiro comando no
    arquivo, porque skill longa e lida por cima.
    """
    texto = _skill()
    pos_regra = texto.index("Diga o custo antes de gastar")
    pos_generate = texto.index("delphi generate")
    assert pos_regra < pos_generate, (
        "a regra do custo tem de aparecer antes do primeiro `generate` no texto"
    )
    assert "2.106" in texto or "2106" in texto, (
        "a conta da bateria da Morada e o que torna o custo concreto"
    )


def test_a_skill_proibe_passar_as_flags_de_portao_em_silencio():
    """`--allow-uncontaminated` e `--exploratory` mudam o SIGNIFICADO do run.

    Um agente que as passa para "destravar" produz um numero que a pessoa vai
    reportar como publicavel. E o pior tipo de ajuda: funciona, e mente.
    """
    texto = _skill()
    assert "--allow-uncontaminated" in texto and "--exploratory" in texto
    assert "silêncio" in texto or "conta própria" in texto, (
        "a skill precisa proibir explicitamente passar essas flags sozinho"
    )


def test_a_skill_registra_a_armadilha_do_pkill():
    """`pkill -f delphi` matou o postmaster do Postgres numa sessao real.

    O cluster de desenvolvimento fica em `/tmp/delphi-*`, entao o padrao casa com
    o processo do BANCO. O sintoma aparece longe da causa: consultas passam a
    falhar e ninguem liga ao `pkill` de cinco minutos antes.
    """
    texto = _skill()
    assert "pkill -f delphi" in texto
    assert "lsof -ti tcp:8000" in texto, "a skill precisa dar a alternativa"
