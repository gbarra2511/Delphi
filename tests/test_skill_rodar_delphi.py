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
    # A `description` tem de casar com o que a PESSOA diz, e nao so com o nome
    # da ferramenta. Verificar UMA frase exata amarraria o teste a redacao; o que
    # importa e haver ao menos um sintoma reconhecivel.
    sintomas = ("não consigo", "não funciona", "o que preciso", "nunca usou")
    assert any(s in cabeca for s in sintomas), (
        "a descricao nao casa com nenhum sintoma que a pessoa relataria: "
        f"esperava um de {sintomas}"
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
    # A regra pode ser redigida de varias formas; o que nao pode e vir DEPOIS do
    # primeiro comando que gasta.
    candidatas = [
        i for f in ("custo antes de gastar", "gaste sem dizer o número",
                    "diga o número", "Diga a conta")
        if (i := texto.find(f)) >= 0
    ]
    assert candidatas, "a regra do custo desapareceu do texto"
    pos_generate = texto.index("delphi generate")
    assert min(candidatas) < pos_generate, (
        "a regra do custo tem de aparecer antes do primeiro `generate` no texto "
        "— skill longa e lida por cima"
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


def test_a_skill_descreve_o_que_um_CLONE_VIRGEM_realmente_tem():
    """Ela promete "verificado num clone virgem". Se mentir, o agente promete errado.

    Verificado de verdade: `models.yaml` e `tools.json` sao IGNORADOS, entao um
    clone nao os tem. Mas `models.yaml.example` esta versionado, e as ferramentas
    se auto-semeiam — cinco vem registradas sem `tools.json` existir.

    A confusao aqui e caras nos dois sentidos: um agente que acha que precisa de
    `tools.json` vai tentar criar um; um que acha que `models.yaml` vem no clone
    vai dizer que esta tudo pronto quando nao esta.
    """
    import subprocess

    def rastreado(caminho: str) -> bool:
        saida = subprocess.run(
            ["git", "ls-files", caminho], cwd=RAIZ, capture_output=True, text=True
        ).stdout
        return bool(saida.strip())

    texto = _skill()

    assert not rastreado("models.yaml"), (
        "`models.yaml` passou a ser versionado; a skill ainda manda copiar o exemplo"
    )
    assert rastreado("models.yaml.example"), (
        "o exemplo sumiu, e a skill manda `cp models.yaml.example models.yaml`"
    )
    assert "cp models.yaml.example models.yaml" in texto

    assert not rastreado("tools.json"), "`tools.json` passou a ser versionado"
    assert "auto-semeiam" in texto or "se auto-semeiam" in texto, (
        "a skill precisa dizer que as ferramentas nao dependem de `tools.json`"
    )

    for perfil in ("profiles/delphi", "profiles/morada"):
        assert rastreado(perfil), f"{perfil} deixou de vir no clone"


def test_a_skill_avisa_que_a_credencial_pode_ser_do_AGENTE():
    """A armadilha que so aparece quando um agente sobe a plataforma.

    Muitos ambientes de agente ja exportam `ANTHROPIC_API_KEY`. Num clone
    recem-feito o `/api/relay/status` diz `ready: true` por causa DISSO — e o
    agente conclui que a pessoa esta pronta. Ela nao esta: quando abrir o
    terminal dela, nao havera nada.

    Aconteceu ao escrever esta skill. O clone virgem apareceu com roteador
    pronto, e a credencial vinha da variavel de ambiente da minha sessao — o
    `~/.delphi/credentials.json` estava vazio.
    """
    texto = _skill()
    assert "pode não ser da pessoa" in texto
    assert "api/credentials" in texto, (
        "a skill precisa dar o comando que revela a ORIGEM da credencial"
    )
    assert '"source"' in texto or "source" in texto


def test_a_skill_ensina_a_ESCADA_e_nao_uma_lista_de_requisitos():
    """Pedir cinco coisas no primeiro contato e como se perde o usuario.

    A ordem importa: chegar a uma tela aberta ANTES de pedir qualquer coisa, e
    depois um degrau por vez, cada um dizendo o que habilita.
    """
    texto = _skill()
    for degrau in range(6):
        assert f"### Degrau {degrau}" in texto, f"falta o degrau {degrau}"

    pos_tela = texto.index("localhost:8000")
    pos_chave = texto.index("Degrau 3")
    assert pos_tela < pos_chave, (
        "a tela aberta tem de vir antes de pedir credencial no texto"
    )
    assert "um degrau por vez" in texto


def test_a_skill_proibe_ESCREVER_nos_dados_da_pessoa_para_verificar():
    """A regra que faltava, e a falta custou dados reais.

    Eu havia escrito "nao apague sem perguntar" e **nao** escrito "nao escreva".
    Um agente entao mandou uma mensagem na Arena do usuario para provar que o
    historico retomado chegava ao modelo — prova legitima, turno gravado na
    conversa dele — e renomeou uma conversa para mudar o `updated_at` e reordenar
    a lista.

    Nenhum dos dois apagou nada, e os dois foram reportados. A lacuna era da
    instrucao: verificar e obrigacao do agente, mas fazer isso em dados de
    trabalho de alguem nao e.
    """
    texto = _skill()
    assert "ESCREVER nos dados" in texto
    assert "DELPHI_DATABASE_URL" in texto, (
        "a proibicao precisa vir com a alternativa: um banco descartavel"
    )
