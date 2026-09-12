"""As regras de dependencia do frontend, verificadas.

`frontend/ARCHITECTURE.md` afirma que as tres regras "sao verificaveis com um
grep, e um grep que falha e um erro de arquitetura, nao uma questao de gosto".
Uma afirmacao dessas so vale se alguem rodar o grep — e disciplina nao roda
grep. Estes testes rodam.

Sao baratos (leem alguns kB de texto), nao compilam nada e nao precisam de
Node instalado, entao cabem na suite de Python sem pesar.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend" / "src"

#: Qualquer forma de importacao/reexportacao com caminho relativo.
_IMPORT = re.compile(r"""from\s+["']([^"']+)["']""")


def _fontes(subdir: str) -> list[Path]:
    raiz = SRC / subdir
    if not raiz.is_dir():
        return []
    return [p for p in raiz.rglob("*") if p.suffix in (".ts", ".tsx")]


def _alvos(arquivo: Path) -> list[Path]:
    """Para onde cada importacao relativa deste arquivo aponta, resolvido."""
    texto = arquivo.read_text(encoding="utf-8")
    saida = []
    for destino in _IMPORT.findall(texto):
        if not destino.startswith("."):
            continue  # pacote npm
        saida.append((arquivo.parent / destino).resolve())
    return saida


def _dentro_de(caminho: Path, subdir: str) -> bool:
    return str(caminho).startswith(str((SRC / subdir).resolve()))


def test_shared_does_not_import_from_features():
    """Um componente do design system que conhece `RunListing` deixou de ser
    design system."""
    infracoes = [
        f"{arquivo.relative_to(SRC)} -> {alvo}"
        for arquivo in _fontes("shared")
        for alvo in _alvos(arquivo)
        if _dentro_de(alvo, "features")
    ]
    assert infracoes == []


def test_shared_does_not_import_from_app():
    """`app/` compoe a aplicacao; ninguem importa de la."""
    infracoes = [
        f"{arquivo.relative_to(SRC)} -> {alvo}"
        for arquivo in _fontes("shared")
        for alvo in _alvos(arquivo)
        if _dentro_de(alvo, "app")
    ]
    assert infracoes == []


def test_a_feature_does_not_import_from_a_sibling_feature():
    """Se duas features precisam da mesma coisa, ela sobe para `shared/`.

    E a regra que mais e violada na pratica, porque violar resolve o problema
    imediato: basta importar o tipo do vizinho. O custo aparece depois, quando
    apagar uma feature quebra outra que ninguem lembrava que dependia dela.
    """
    raiz_features = (SRC / "features").resolve()
    infracoes = []

    for arquivo in _fontes("features"):
        dona = arquivo.resolve().relative_to(raiz_features).parts[0]
        for alvo in _alvos(arquivo):
            if not _dentro_de(alvo, "features"):
                continue
            vizinha = alvo.relative_to(raiz_features).parts[0]
            if vizinha != dona:
                infracoes.append(f"{arquivo.relative_to(SRC)} -> features/{vizinha}")

    assert infracoes == []


def test_no_layout_class_travels_as_a_prop():
    """A regua lateral e importada, nao recebida.

    `rail` como prop era uma primitiva de layout viajando como dado — o
    sintoma de que o componente de layout nao existia. Agora existe
    (`PageContainer`), e a constante `RAIL` cobre as duas telas que nao rolam
    como pagina.
    """
    ofensores = [
        str(arquivo.relative_to(SRC))
        for arquivo in _fontes("features") + _fontes("app") + _fontes("shared")
        if re.search(r"\brail\s*[,?:]", arquivo.read_text(encoding="utf-8"))
    ]
    assert ofensores == []


def test_annotation_decision_panel_does_not_cover_the_answers():
    """O formulario de voto pode ser alto demais para funcionar como overlay.

    Respostas longas precisam continuar legiveis enquanto a pessoa compara os
    dois lados. O painel de decisao portanto fica depois delas no fluxo normal
    do documento; `sticky bottom-*` o faria cobrir ambos os cards em janelas
    baixas.
    """
    fonte = (
        SRC / "features" / "annotate" / "components" / "Annotate.tsx"
    ).read_text(encoding="utf-8")

    assert 'className="sticky bottom-' not in fonte
    assert 'overflow-y-auto pb-8 pt-5' in fonte


#: `.catch(` seguido de uma arrow que devolve `undefined`/`null`, com qualquer
#: espaco ou quebra de linha no meio.
_ENGOLE = re.compile(r"\.catch\(\s*\(\s*\)\s*=>\s*(undefined|null)\s*\)")

#: Comentario de bloco, comentario de linha e template literal. Removidos antes
#: da busca porque a DOCUMENTACAO que explica por que o padrao e ruim nao pode
#: ser acusada por ele — senao o incentivo passa a ser nao escrever o
#: comentario.
_COMENTARIO = re.compile(r"/\*.*?\*/|//[^\n]*|`[^`]*`", re.S)


def _engole(fonte: str) -> bool:
    """O ARQUIVO engole um erro em silencio.

    Opera no arquivo inteiro, e nao linha a linha, de proposito: o prettier
    quebra `.catch(() => undefined)` em tres linhas quando a expressao e longa,
    e um teste que procura na linha passaria a nao achar nada — falha em
    silencio de um teste que existe justamente para impedir falha em silencio.
    """
    return bool(_ENGOLE.search(_COMENTARIO.sub("", fonte)))


def test_no_screen_swallows_an_error_silently():
    """`.catch(() => undefined)` esvazia a tela sem dizer por que.

    A excecao sao os dois recursos ACESSORIOS da arena — cenarios e o aviso de
    aceleracao —, cuja ausencia nao impede conversar. Eles ficam nomeados aqui
    para que a lista seja uma decisao, e nao um efeito colateral.
    """
    permitidos = {
        # Cenarios e aviso de aceleracao: a ausencia nao impede conversar.
        "features/arena/ArenaPage.tsx",
        # As contagens de pendencia da navegacao. Um selo ausente nao impede
        # ninguem de trabalhar; derrubar a barra por causa dele trocaria um
        # detalhe por um bloqueio. O ERRO DE AMBIENTE, que importa, continua
        # sendo tratado e exibido no rodape da barra.
        "app/AppShell.tsx",
    }
    ofensores = {
        str(arquivo.relative_to(SRC))
        for arquivo in _fontes("features") + _fontes("app")
        if _engole(arquivo.read_text(encoding="utf-8"))
    }
    assert ofensores <= permitidos, f"engolindo erro em silencio: {sorted(ofensores)}"


def test_the_swallow_detector_survives_reformatting():
    """Meta-teste: o detector nao pode depender de formatacao.

    Sem isto, o dia em que o prettier quebrar a expressao em tres linhas o teste
    acima passa a aprovar tudo — e ninguem percebe, porque teste que passa nao
    chama atencao.
    """
    assert _engole("api.x().catch(() => undefined);")
    assert _engole("api\n  .x()\n  .catch(\n    () => undefined\n  );")
    assert _engole("api.x().catch(() => null);")
    # Comentario e template literal nao contam.
    assert not _engole("// nunca use .catch(() => undefined) aqui")
    assert not _engole("/* o padrao `.catch(() => undefined)` e proibido */")
    # E um catch que TRATA nao e ofensa.
    assert not _engole("api.x().catch((e) => setError(e.message));")


def test_the_legacy_vanilla_frontend_is_gone():
    """`web/` servia a aplicacao ERRADA quando `dist/` faltava."""
    assert not (ROOT / "web").exists()


# ── aderencia ao design system ───────────────────────────────────────────
#
# O zip do design system traz `_adherence.oxlintrc.json`, que proibe hex cru e
# px cru. Em vez de acrescentar o oxlint ao projeto, a regra vira teste — que e
# o mecanismo que este repositorio ja usa para tudo que a documentacao afirma.
#
# O que se protege aqui e a camada semantica. Um `#0E131F` escrito a mao numa
# tela sobrevive a qualquer repintura de `ds/semantic.css`, e a divergencia e
# silenciosa: nada quebra, a tela so fica um pouco errada.

#: Hex de tres a oito digitos.
_HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")

#: `12px` cru. A grade e de 4px e vive em `ds/spacing.css`.
_PX = re.compile(r"\b\d+px\b")

#: Valores em px que o Tailwind exige na propria sintaxe, ou que sao limites
#: fisicos e nao degraus de uma escala.
_PX_PERMITIDOS = re.compile(
    r"""
    min-h-\[\d+px\]        # alvo de toque: 32/40/44 sao minimos, nao escala
    | max-h-\[\d+px\]
    | w-\[\d+px\]          # selo de 15px
    | h-\[\d+px\]
    # O filete de 3px do item ativo e do bloco de destaque. E espessura de
    # traco, nao degrau de espacamento — a grade de 4px nao tem 3.
    | border-[a-z]-\[\d+px\]
    | \(min-width:\s*\d+px\)   # media query
    | \d+px\s+solid            # borda declarada inline
    # Gradiente: `2px 6px` da hachura e a ESPECIFICACAO de um padrao — a
    # largura do traco e do vao —, nao um degrau de espacamento.
    | gradient\(
    | currentColor\s+0\s+\d+px
    | transparent\s+\d+px
    # A mesma parada de gradiente, mas depois de uma `var(...)`:
    # `var(--border-default) 0 1px`. A janela de contexto do teste tem 20
    # caracteres, e o nome da variavel sozinho ja a consome — entao `gradient(`
    # fica fora de alcance e a parada era acusada. E especificacao de padrao,
    # como as duas linhas acima.
    | \)\s+0\s+\d+px
    """,
    re.X,
)


def _sem_comentario(fonte: str) -> str:
    """Sem comentario e sem template literal.

    A DOCUMENTACAO cita hex — `accent-600` = `#0E131F` aparece explicado em
    varios lugares — e acusa-la seria o incentivo errado: ninguem escreveria a
    explicacao.
    """
    return _COMENTARIO.sub("", fonte)


def test_no_screen_hardcodes_a_hex_colour():
    """Cor vem de token. Sempre.

    Um hex cru numa tela sobrevive a qualquer repintura de `ds/semantic.css`,
    e sobrevive em silencio.
    """
    ofensores = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        for achado in _HEX.findall(_sem_comentario(arquivo.read_text(encoding="utf-8"))):
            ofensores.append(f"{arquivo.relative_to(SRC)}: {achado}")
    assert ofensores == [], (
        "hex cru fora dos tokens:\n  "
        + "\n  ".join(ofensores)
        + "\n\nUse um apelido semantico (`text-primary`, `bg-decisive-bg`) ou, "
        "se o valor e novo, acrescente-o a `styles/ds/`."
    )


def test_no_screen_hardcodes_a_pixel_step():
    """Espaco vem da grade de 4px.

    A excecao sao os minimos fisicos — 44px de alvo de toque, 3px de filete —,
    que nao sao degraus de escala e ficam listados em `_PX_PERMITIDOS`.
    """
    ofensores = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        texto = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        for m in _PX.finditer(texto):
            janela = texto[max(0, m.start() - 20) : m.end() + 12]
            if _PX_PERMITIDOS.search(janela):
                continue
            ofensores.append(f"{arquivo.relative_to(SRC)}: {m.group()}")
    assert ofensores == [], (
        "px cru fora da grade:\n  " + "\n  ".join(ofensores)
    )


def test_the_accent_never_touches_a_number():
    """O acento e chrome de interface, nunca medida.

    Cinco lugares e nenhum a mais: anel de foco, filete do item ativo, link e
    selecao, cursor de streaming, e um botao agentico por tela. O acento ao lado
    de um numero diria "este valor e especial" — e nesta aplicacao cor ao lado
    de numero significa estado epistemico, que o acento nao e.
    """
    # `IntervalBar`, `Metric` e `OrderTable` sao os componentes que desenham
    # numero comparavel. Nenhum deles pode citar o acento.
    numericos = [
        SRC / "features/runs/components/IntervalBar.tsx",
        SRC / "features/runs/components/OrderTable.tsx",
        SRC / "shared/ui/Metric.tsx",
    ]
    ofensores = [
        str(p.relative_to(SRC))
        for p in numericos
        if p.exists() and "accent" in _sem_comentario(p.read_text(encoding="utf-8"))
    ]
    assert ofensores == [], f"acento encostando em numero: {ofensores}"


def test_the_primary_action_stays_black():
    """`--accent` (azul) e `--action-primary-bg` (preto) sao tokens
    separados, e confundi-los pintaria de azul todo botao da aplicacao.

    Este teste le o token, nao a classe: e a fronteira que importa.
    """
    semantic = (SRC / "styles/ds/semantic.css").read_text(encoding="utf-8")
    assert "--action-primary-bg: var(--ink-600)" in semantic
    assert "--accent: var(--azure-500)" in semantic


# ── contraste ────────────────────────────────────────────────────────────
#
# A auditoria de UX pegou uma falha real e ja embarcada: `--text-tertiary`
# dava 2,54:1 sobre branco, e nao era decoracao — carrega as dicas da
# navegacao, os resumos dos passos do onboarding e as linhas de meta. Texto de
# verdade, ilegivel para quem tem baixa visao.
#
# Corrigido em `ds/semantic.css`. Este teste existe para que a proxima
# repintura nao reintroduza a falha em silencio: nada quebra, a tela so fica
# um pouco menos legivel, e ninguem percebe.

_HEX_VAR = re.compile(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})\b")
_ALIAS = re.compile(r"--([\w-]+):\s*var\(--([\w-]+)\)")


def _luminancia(hexa: str) -> float:
    hexa = hexa.lstrip("#")
    canais = [int(hexa[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contraste(a: str, b: str) -> float:
    la, lb = _luminancia(a), _luminancia(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _resolver(tokens: dict[str, str], nome: str) -> str | None:
    """Segue os apelidos ate um hex. `--text-primary` -> `--grey-900` -> hex."""
    visto = set()
    while nome in tokens and nome not in visto:
        visto.add(nome)
        valor = tokens[nome]
        if valor.startswith("#"):
            return valor
        nome = valor
    return None


def _tokens(bloco: str) -> dict[str, str]:
    saida = {n: v for n, v in _HEX_VAR.findall(bloco)}
    saida.update({n: alvo for n, alvo in _ALIAS.findall(bloco)})
    return saida


def test_body_text_tokens_meet_wcag_aa():
    """Os niveis de texto passam 4,5:1 sobre a superficie da pagina.

    `--text-muted` fica de fora e em 3:1: ele e o `—` de uma medida ausente e
    PRECISA ler como buraco, nao como valor — mas abaixo de 3:1 ficava
    invisivel, e "nao medido" e informacao.
    """
    ds = SRC / "styles" / "ds"
    tokens = _tokens((ds / "colors.css").read_text(encoding="utf-8"))
    semantic = (ds / "semantic.css").read_text(encoding="utf-8")

    # Só o bloco `:root` — o `.dark` tem outra superfície e é checado abaixo.
    claro = semantic.split(".dark {")[0]
    tokens.update(_tokens(claro))

    fundo = _resolver(tokens, "surface-page")
    assert fundo, "nao consegui resolver --surface-page"

    falhas = []
    for nivel, minimo in (("text-primary", 4.5), ("text-secondary", 4.5), ("text-tertiary", 4.5), ("text-muted", 3.0)):
        cor = _resolver(tokens, nivel)
        assert cor, f"nao consegui resolver --{nivel}"
        r = _contraste(cor, fundo)
        if r < minimo:
            falhas.append(f"--{nivel} = {cor} sobre {fundo}: {r:.2f}:1 (minimo {minimo})")

    assert falhas == [], "contraste insuficiente:\n  " + "\n  ".join(falhas)


def test_the_accent_stays_findable_in_both_themes():
    """O acento carrega FOCO e LINK, e um deles reprovando e uma barreira.

    Este teste existe por causa de uma troca de matiz. O acento era violeta
    (#7C56FF) e virou azul (#3170CF) para caber no mesmo mundo do desenho da
    tela de entrada — a marca preta e um azul-preto frio, e o violeta lia como
    uma segunda identidade emprestada ao lado dela.

    Uma troca de matiz nao quebra nada: nada erra, o build passa, e o link so
    fica um pouco menos legivel. A primeira tentativa dessa troca deixou tres
    valores roxos crus para tras (`rgb(124 86 255 / 0.14)` em dois arquivos e a
    rampa inteira do preset), e nenhum teste reclamou. Agora reclama.

    Os dois pisos sao os da WCAG e sao diferentes de proposito: link e TEXTO e
    quer 4,5:1; anel de foco e componente grafico e quer 3:1.
    """
    ds = SRC / "styles" / "ds"
    primitivas = _tokens((ds / "colors.css").read_text(encoding="utf-8"))
    semantic = (ds / "semantic.css").read_text(encoding="utf-8")
    claro, escuro = semantic.split(".dark {")[0], semantic.split(".dark {")[1]

    falhas = []
    for tema, bloco in (("claro", claro), ("escuro", escuro)):
        tokens = dict(primitivas)
        tokens.update(_tokens(bloco))
        fundo = _resolver(tokens, "surface-page")
        assert fundo, f"[{tema}] nao consegui resolver --surface-page"

        for nome, minimo in (("text-link", 4.5), ("text-link-hover", 4.5), ("accent", 3.0)):
            cor = _resolver(tokens, nome)
            assert cor, f"[{tema}] nao consegui resolver --{nome}"
            r = _contraste(cor, fundo)
            if r < minimo:
                falhas.append(
                    f"[{tema}] --{nome} = {cor} sobre {fundo}: {r:.2f}:1 (minimo {minimo})"
                )

    assert falhas == [], "acento ilegivel:\n  " + "\n  ".join(falhas)


def test_no_purple_survived_the_hue_swap():
    """Nenhum hex do violeta antigo sobrou solto.

    O `--violet-*` foi renomeado com um `replace`, e `replace` nao alcanca
    valor cru: `rgb(124 86 255 / 0.14)` e a rampa hardcoded do preset ficaram
    roxas dentro de um sistema que tinha deixado de ser. O resultado e o pior
    tipo de bug de cor — coerente em quase toda parte, e roxo em tres.
    """
    velhos = ("7c56ff", "6a3df0", "9d84ff", "bfaeff", "124 86 255")
    arquivos = list((SRC / "styles").rglob("*.css")) + list((SRC / "styles").rglob("*.js"))
    ofensores = [
        f"{p.relative_to(SRC)}: {v}"
        for p in arquivos
        for v in velhos
        # `_sem_comentario` porque a HISTORIA cita o hex antigo: `colors.css`
        # e `DESIGN.md` explicam de onde o azul veio, e acusar a explicacao
        # seria o incentivo errado — ninguem escreveria a explicacao.
        if v in _sem_comentario(p.read_text(encoding="utf-8")).lower()
    ]
    assert ofensores == [], f"violeta sobrevivente: {ofensores}"


def test_the_contrast_check_actually_catches_a_failure():
    """Meta-teste: o calculo tem que reprovar o que reprovava antes.

    `#9ca3af` sobre branco era o valor embarcado, e da 2,54:1.
    """
    assert _contraste("#9ca3af", "#ffffff") < 4.5
    assert _contraste("#6b7280", "#ffffff") >= 4.5
    assert _contraste("#0e131f", "#ffffff") > 15


def test_no_screen_uses_a_raw_grey_class():
    """Tela usa APELIDO semantico, nunca a escala crua.

    Eram 439 ocorrencias de `text-gray-500 dark:text-gray-400` e parecidas
    espalhadas por quinze arquivos. O custo nao e estetico: cada uma e um lugar
    que `ds/semantic.css` NAO alcanca, entao repintar a aplicacao passava a
    exigir varrer arquivo por arquivo — e a varredura sempre esquece um.

    As primitivas continuam validas onde precisam de alfa (`bg-red-900/20`) ou
    onde a cor e semantica do Tailwind por convencao (verde, ambar, vermelho).
    O que esta proibido e o CINZA, porque e exatamente o que a camada semantica
    cobre.
    """
    _CINZA = re.compile(r"\b(?:dark:)?(?:[a-z-]+:)?(?:bg|text|border|ring|divide|accent)-gray-\d+")

    ofensores = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        for achado in _CINZA.findall(_sem_comentario(arquivo.read_text(encoding="utf-8"))):
            ofensores.append(f"{arquivo.relative_to(SRC)}: {achado}")

    assert ofensores == [], (
        "escala de cinza crua numa tela:\n  "
        + "\n  ".join(sorted(set(ofensores)))
        + "\n\nUse o apelido semantico — `text-secondary`, `bg-card`, "
        "`border-default`. A lista esta em `styles/ds/semantic.css`."
    )


#: A classe que nomeia a VARIAVEL em vez do utilitario.
#:
#: `--surface-inverse` gera `bg-inverse`, nao `bg-surface-inverse`; o eixo ja
#: esta no prefixo e repeti-lo produz uma classe que nao existe. As palavras
#: abaixo sao os eixos: se uma delas aparece DEPOIS de `bg-`/`text-`/`border-`,
#: alguem copiou o nome da var.
_CLASSE_FANTASMA = re.compile(
    r"\b(?:[a-z-]+:)*(?:bg|text|border|ring|divide|fill|stroke)-"
    r"(?:surface|state|action-primary|text|border)-[a-z-]+"
)


def test_no_screen_names_a_css_var_where_a_class_goes():
    """Classe inexistente nao quebra o build — ela desaparece.

    Este teste nasceu de um bug que chegou a tela: o compositor da Arena pedia
    `bg-surface-inverse`, que e o nome da CSS var. O utilitario e `bg-inverse`.
    O Tailwind nao emite nada para uma classe que nao conhece, entao a caixa
    saiu TRANSPARENTE — um campo claríssimo sobre a pagina branca, com
    placeholder cinza em cima. Nada falhou: nem o `tsc`, nem o build, nem os
    outros testes. Ninguem descobre isso lendo codigo; descobre olhando a tela
    e achando que o desenho e ruim.

    A confusao tem forma fixa — o eixo repetido — e essa forma da grep.
    """
    ofensores = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        texto = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        for achado in _CLASSE_FANTASMA.findall(texto):
            ofensores.append(f"{arquivo.relative_to(SRC)}: {achado}")

    assert ofensores == [], (
        "classe que nomeia a variavel em vez do utilitario:\n  "
        + "\n  ".join(sorted(set(ofensores)))
        + "\n\nO eixo ja esta no prefixo: `--surface-inverse` -> `bg-inverse`, "
        "`--text-primary` -> `text-primary`, `--border-default` -> "
        "`border-default`. Os mapas validos estao em `styles/design-preset.js`."
    )


def test_the_ghost_class_detector_catches_the_bug_it_was_born_from():
    """Meta-teste: o padrao real, e um vizinho legitimo que nao pode acusar."""
    assert _CLASSE_FANTASMA.findall("bg-surface-inverse") == ["bg-surface-inverse"]
    assert _CLASSE_FANTASMA.findall("placeholder:text-text-primary")
    assert _CLASSE_FANTASMA.findall("bg-inverse") == []
    assert _CLASSE_FANTASMA.findall("text-primary bg-accent-soft border-default") == []


def test_the_empty_state_tile_is_not_hand_rolled():
    """`EmptyState` desenha o proprio ladrilho de icone.

    As mesmas seis classes estavam copiadas em OITO telas. E o tipo de
    duplicacao que faz uma delas ficar com outro raio na primeira vez que
    alguem ajusta, e ninguem percebe porque as oito nunca aparecem juntas.
    """
    ofensores = [
        str(arquivo.relative_to(SRC))
        for arquivo in _fontes("features") + _fontes("app")
        if "shadow-gray-900/20" in arquivo.read_text(encoding="utf-8")
    ]
    assert ofensores == [], f"ladrilho desenhado a mao em: {ofensores}"


def test_the_relay_history_comes_from_a_ref_not_from_state():
    """O historico do relay e lido de um REF, e isto pinou um bug embarcado.

    A versao anterior lia o historico de DENTRO do updater do `setTurnos`:

        let historico = [];
        setTurnos((prev) => { historico = historicoEntregue(prev); ... });
        streamRelay({ history: historico })   // <- ainda vazio

    O updater do React nao roda na hora, roda na renderizacao. Entao a
    requisicao saia com o valor de ANTES — `[]` — e o modelo respondia "nao
    consigo lembrar das perguntas anteriores". Ele estava certo: ninguem tinha
    mandado.

    O defeito tinha a pior forma possivel: o turno 1 FUNCIONAVA, porque ali o
    historico e vazio de verdade. So aparecia no segundo turno, e a essa altura
    parece limitacao do modelo em vez de bug da tela.

    Este teste le a FORMA da correcao, nao o comportamento — nao ha runner de
    JS aqui. E o suficiente para a proxima refatoracao que "simplificar" o ref
    de volta para leitura de estado falhar em vez de passar.
    """
    fonte = (SRC / "features/relay/useRelay.ts").read_text(encoding="utf-8")

    assert "historicoRef" in fonte, "o ref do historico desapareceu"
    assert "historicoRef.current.slice()" in fonte, (
        "o envio deixou de ler o ref de forma sincrona — e o caminho de volta "
        "para o bug do historico vazio"
    )

    # E a regra que causou o bug: nada de atribuir a variavel de fora dentro do
    # updater. `historicoEntregue` era a funcao que fazia isso, e ela foi
    # apagada de proposito — uma regra, um lugar.
    assert "historicoEntregue" not in _sem_comentario(fonte), (
        "`historicoEntregue` voltou. Ela derivava o historico do estado no "
        "momento do envio, que e exatamente onde o valor esta velho."
    )


def test_dark_is_the_default_and_the_two_places_agree():
    """O tema escuro e o padrao, e ele esta escrito em DOIS lugares.

    `index.html` precisa aplicar a classe antes do bundle carregar, senao a
    tela pisca branca em cada recarga e quem abre `/runs` direto cai no claro —
    a tela de entrada era a unica que escrevia `.dark`, e o padrao do produto
    nao pode depender de por qual porta a pessoa entrou.

    O preco de resolver isso e uma duplicacao: a chave do localStorage e a
    regra de leitura existem no HTML e no React. Duas copias de uma regra
    divergem em silencio — o HTML continua escuro, o React monta claro, e a
    tela pisca ao contrario. Este teste le a forma das duas.
    """
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    # A regra do React mudou de casa: estava em `EntradaPage`, e virou
    # `shared/lib/tema.ts` quando Configuracao passou a ter o mesmo controle.
    # Tres copias de uma regra divergem em silencio; o modulo e a copia unica, e
    # o script de `index.html` e a segunda LEGITIMA — ele aplica a classe antes
    # do bundle, senao a tela pisca branca em cada recarga.
    tema = (SRC / "shared/lib/tema.ts").read_text(encoding="utf-8")

    assert 'localStorage.getItem("delphi:tema")' in html, (
        "o script de tema de `index.html` deixou de ler a chave guardada"
    )
    assert 'CHAVE_DO_TEMA = "delphi:tema"' in tema, (
        "a chave do tema mudou no React e nao no `index.html`"
    )

    # A regra e "escuro a menos que o guardado seja claro", nas duas pontas.
    # Escrita como `=== "escuro"` ela daria CLARO para quem nunca escolheu, que
    # e o padrao errado — e so num dos dois lados, que e pior que nos dois.
    assert '!== "claro"' in html, "`index.html` deixou de nascer escuro"
    assert '=== "claro"' in tema and '"escuro"' in tema, (
        "`tema.ts` deixou de nascer escuro"
    )

    assert 'classList.add("dark")' in html, (
        "o script perdeu a aplicacao da classe, e o tema volta a valer so "
        "depois que o React monta"
    )

    # E a entrada NAO pode ter a propria copia de volta.
    entrada = (SRC / "app/entrada/EntradaPage.tsx").read_text(encoding="utf-8")
    assert "delphi:tema" not in entrada, (
        "a entrada voltou a ter a propria chave de tema — era assim que o "
        "seletor de idioma dela nao valia para o resto da aplicacao"
    )


def test_the_landing_shows_every_screen_of_the_platform():
    """A miniatura da entrada anuncia as SETE telas, nao cinco.

    `Routing` e `Bench` faltavam — as duas que ninguem adivinha que existem. Uma
    vitrine que esconde duas das sete features anuncia menos produto do que ha,
    e o jeito de isso acontecer e exatamente este: alguem adiciona uma tela na
    barra lateral e nao lembra que a pagina inicial tem a propria lista.
    """
    nav = (SRC / "app/entrada/dados.ts").read_text(encoding="utf-8")
    barra = (SRC / "app/AppSidebar.tsx").read_text(encoding="utf-8")

    # A juncao e pela ROTA, nao pelo rotulo.
    #
    # Antes era `label: "Bench"` — e os rotulos viraram `label: t.nav.bench`
    # quando a plataforma ganhou portugues de verdade. Rota e melhor chave de
    # qualquer forma: ela e identificador estavel, esta documentada no README
    # como a URL que se cola no chat, e nao muda de idioma.
    rotas = set(re.findall(r'to:\s*"/([a-z]+)"', barra))
    assert rotas, "a barra lateral deixou de declarar destinos com `to:`"

    # `config`, `start` e `docs` nao sao features anunciadas: sao preparo e
    # documentacao.
    rotas -= {"config", "start", "docs"}

    # DUAS ROTAS NAO SE CHAMAM COMO A TELA, e a divergencia e deliberada.
    #
    # `/annotate` virou "Label" e `/probe` virou "Bench" porque os nomes antigos
    # descreviam o ato e nao o que a tela entrega. O CAMINHO ficou: ele esta
    # documentado no README como a URL que se cola no chat, e um link ja
    # compartilhado que passa a dar 404 e a forma mais barata de fazer alguem
    # desconfiar da ferramenta inteira.
    NOME_DA_TELA = {"annotate": "Label", "probe": "Aptitude"}

    faltando = sorted(
        r for r in rotas if NOME_DA_TELA.get(r, r).lower() not in nav.lower()
    )
    assert faltando == [], (
        f"telas que existem na barra e nao na pagina inicial: {faltando}"
    )


def test_no_screen_puts_a_LETTER_where_the_mark_goes():
    """O ladrilho da marca leva `DelphiMark`, nunca a inicial.

    O `D` num quadrado preto era marcador de posicao de quando a marca nao
    existia. Ele sobreviveu em TRES lugares depois de a marca ser desenhada — o
    cabecalho da barra (que aparece em toda tela), o do onboarding e o da
    miniatura da entrada — porque cada um foi escrito numa hora diferente e
    nenhum deles quebra ao ficar velho.

    A inicial tambem contradiz o desenho: o arco de cinco assentos com o
    intervalo embaixo diz o que a plataforma FAZ, e uma letra nao diz nada.
    """
    tijolo = re.compile(r"bg-action[^\"]*\"[^>]*>\s*[A-Z]\s*<", re.S)
    ofensores = [
        str(arquivo.relative_to(SRC))
        for arquivo in _fontes("app") + _fontes("features") + _fontes("shared")
        if tijolo.search(arquivo.read_text(encoding="utf-8"))
    ]
    assert ofensores == [], f"letra no ladrilho da marca em: {ofensores}"


def test_the_letter_tile_detector_catches_the_shape_it_was_born_from():
    """Meta-teste: a forma exata que existia tem que ser pega."""
    tijolo = re.compile(r"bg-action[^\"]*\"[^>]*>\s*[A-Z]\s*<", re.S)
    antes = (
        '<span className="grid h-8 w-8 flex-none place-items-center rounded-xl '
        'bg-action font-heading text-sm font-bold text-action-fg">\n  D\n</span>'
    )
    depois = (
        '<span className="grid h-8 w-8 flex-none place-items-center rounded-xl '
        'bg-action text-action-fg">\n  <DelphiMark size={18} />\n</span>'
    )
    assert tijolo.search(antes), "o detector nao pega o que existia"
    assert not tijolo.search(depois), "o detector acusa a correcao"


def test_text_white_never_sits_on_a_flipping_surface():
    """`text-white` sobre `bg-action` fica BRANCO NO BRANCO no tema escuro.

    `--action-primary-bg` e `--ink-600` no claro e `--grey-100` no escuro: a
    acao primaria inverte junto com a superficie, para continuar sendo a coisa
    de maior contraste da tela. `--action-primary-fg` inverte com ela.

    `text-white` NAO inverte. No claro parecia certo — branco sobre tinta — e no
    escuro virava branco sobre quase-branco. A bolha da mensagem do usuario na
    Arena e na tela de anotacao ficaram ilegiveis, e nada quebrou: o texto
    estava lá, com o mesmo tamanho e na mesma posicao, invisivel.

    Quatro lugares tinham o defeito. O par certo e `bg-action` +
    `text-action-fg`, sempre.
    """
    padrao = re.compile(r'class(Name)?="[^"]*"')
    ofensores = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        for m in padrao.finditer(arquivo.read_text(encoding="utf-8")):
            classe = m.group(0)
            if "bg-action" in classe and "text-white" in classe:
                ofensores.append(f"{arquivo.relative_to(SRC)}: {classe[:90]}")
    assert ofensores == [], (
        "branco no branco no tema escuro — use `text-action-fg`:\n  "
        + "\n  ".join(ofensores)
    )


# ── i18n ──────────────────────────────────────────────────────────────────


def test_the_dictionary_coverage_is_enforced_by_the_compiler():
    """Chave que falta no portugues tem de ser erro de COMPILACAO.

    O truque e frágil de um jeito especifico: `EN` e declarado SEM `as const`,
    entao `typeof EN` tem `string` em cada folha em vez do literal, e
    `PT: Dicionario` passa a exigir todas as chaves aceitando qualquer valor.

    Duas edicoes inocentes matam a garantia sem quebrar nada:

    - por `as const` no `EN` — o `PT` passaria a ter de repetir os literais
      INGLESES, o que e absurdo, e a saida mais rapida seria tirar a anotacao
    - tirar a anotacao `: Dicionario` do `PT` — a partir dai chave faltando e
      `undefined`, e `undefined` renderiza como nada: a tela fica com um buraco
      no lugar do texto, num idioma so, e ninguem procura um bug que so existe
      em portugues

    Este teste le a forma das duas.
    """
    fonte = (SRC / "shared/i18n/dicionario.ts").read_text(encoding="utf-8")

    assert "const EN = {" in fonte, "`EN` mudou de nome ou de forma"
    assert "const EN = {" in fonte and "} as const" not in fonte.split(
        "export type Dicionario"
    )[0], (
        "`EN` ganhou `as const`: o portugues passaria a ter de repetir os "
        "literais ingleses, e a saida rapida seria tirar a anotacao do `PT`"
    )
    assert "export type Dicionario = typeof EN;" in fonte, (
        "`Dicionario` deixou de ser derivado do `EN`"
    )
    assert "const PT: Dicionario = {" in fonte, (
        "o `PT` perdeu a anotacao `: Dicionario`. Sem ela, chave faltando "
        "deixa de ser erro de compilacao e passa a ser um buraco na tela"
    )


def test_the_language_provider_sits_above_the_router():
    """O provider de idioma cobre as DUAS arvores.

    A tela de entrada mora fora do shell — e outra rota, sem barra lateral — e
    era exatamente por isso que a escolha de idioma nao atravessava: ela tinha o
    proprio `useState` e a propria chave de `localStorage`.

    Se o provider descer para dentro do `AppShell`, a entrada volta a ficar de
    fora e o defeito volta, com o mesmo sintoma de antes: o botao diz PT e o
    aplicativo continua em ingles.
    """
    main = (SRC / "main.tsx").read_text(encoding="utf-8")
    assert "IdiomaProvider" in main, "o provider saiu de `main.tsx`"
    assert main.index("<IdiomaProvider>") < main.index("<RouterProvider"), (
        "o `IdiomaProvider` ficou DENTRO do roteador, e a tela de entrada "
        "voltou a ficar fora dele"
    )


def test_no_screen_keeps_its_own_copy_of_a_preference_key():
    """Chave de `localStorage` de tema e idioma mora num lugar so.

    `delphi:tema` estava em tres: `EntradaPage`, o script de `index.html` e (por
    pouco) Configuracao. `delphi:idioma` estava em dois. Duas copias de uma
    regra de preferencia divergem em silencio, e a divergencia aparece como a
    tela piscando ao contrario ou como metade da aplicacao noutra lingua.

    Os donos: `shared/lib/tema.ts`, `shared/i18n/idioma.ts`, e o script em linha
    de `index.html` — que e legitimo porque aplica a classe ANTES do bundle.
    """
    donos = {
        "shared/lib/tema.ts",
        "shared/i18n/idioma.ts",
    }
    intrusos = []
    for arquivo in _fontes("app") + _fontes("features") + _fontes("shared"):
        rel = str(arquivo.relative_to(SRC))
        if rel in donos:
            continue
        texto = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        for chave in ("delphi:tema", "delphi:idioma"):
            if chave in texto:
                intrusos.append(f"{rel}: {chave}")
    assert intrusos == [], f"copia de chave de preferencia em: {intrusos}"


def test_a_tela_do_hub_NAO_monta_o_nome_do_download():
    """`hf.co/{repo}:{quant}` sai do backend pronto, no campo `pull`.

    Montar no frontend pareceria mais simples — e uma interpolacao de uma linha.
    Mas poria a regra em duas linguagens, e a copia duplicada seria justamente a
    que nenhum teste cobre: no dia em que o Ollama mudar o prefixo, o Python
    continua verde e a tela passa a pedir um repositorio que nao existe.

    Por isso `GET /api/hub/files` devolve cada quantizacao com o `pull` embutido,
    e a tela so repassa.
    """
    fonte = (SRC / "shared/models/ProcedenciaHub.tsx").read_text(encoding="utf-8")
    limpo = _sem_comentario(fonte)

    assert "hf.co/" not in limpo, (
        "a tela voltou a montar o nome do download; ele vem no campo `pull` da "
        "rota `/api/hub/files`"
    )
    assert "q.pull" in limpo, "a tela deixou de repassar o `pull` que a rota entrega"


def test_existe_UM_cliente_de_download_de_modelo():
    """Quem baixa e `pullModel`, em `shared/lib/modelos.ts`. So ele.

    Sao gigabytes por stream de SSE, com erro que chega DENTRO do corpo em vez
    de como status HTTP — a requisicao ja respondeu 200 quando o Ollama descobre
    que o repositorio e gated ou que faltou disco. Uma segunda copia dessa
    leitura seria a que esquece de olhar `evento.error`, e o sintoma e uma barra
    que chega a 100% e nao instala nada.

    Duas telas baixam (a configuracao e o seletor de procedencia) e ambas chamam
    a mesma funcao. Este teste falha se aparecer um segundo `fetch` para a rota
    de pull.
    """
    dono = "shared/lib/modelos.ts"
    intrusos = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        rel = str(arquivo.relative_to(SRC))
        if rel == dono:
            continue
        limpo = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        if "/api/setup/pull" in limpo:
            intrusos.append(rel)

    assert intrusos == [], (
        "segundo cliente de download em: "
        + ", ".join(intrusos)
        + f" — use `pullModel` de `{dono}`"
    )


def test_download_de_modelo_pode_ser_cancelado_nas_duas_telas():
    """Cancelar fecha a requisicao que liga o navegador ao pull do Ollama.

    Nao basta esconder a barra: sem `AbortController`, o servidor continua
    transferindo gigabytes depois que a pessoa acredita ter parado. A tela de
    configuracao e o seletor compartilhado sao as duas entradas para o mesmo
    download e ambas precisam repassar o sinal ao cliente unico.
    """
    cliente = (SRC / "shared/lib/modelos.ts").read_text(encoding="utf-8")
    servidor = (ROOT / "src/delphi_app/setup_api.py").read_text(encoding="utf-8")
    configuracao = (SRC / "features/setup/SetupPage.tsx").read_text(
        encoding="utf-8"
    )
    seletor = (SRC / "shared/models/SeletorDeModelo.tsx").read_text(
        encoding="utf-8"
    )

    assert "signal?: AbortSignal" in cliente
    assert "signal," in cliente
    assert "aclosing(pull_model(pedido.name))" in servidor
    for nome, fonte in (("configuracao", configuracao), ("seletor", seletor)):
        assert "new AbortController()" in fonte, f"{nome} nao cria cancelamento"
        assert ".abort()" in fonte, f"{nome} nao oferece a acao de parar"
        assert "controle.signal" in fonte, f"{nome} nao repassa o cancelamento"


def test_configuracao_distingue_instalado_de_atribuido_ao_estudo():
    """Um modelo no Ollama nao ocupa A ou B ate ser escolhido e salvo."""
    configuracao = (SRC / "features/setup/SetupPage.tsx").read_text(
        encoding="utf-8"
    )

    assert "SeletorInstalado" in configuracao
    assert "setupApi.save" in configuracao
    assert "modeloNoAssento" in configuracao


def test_nenhum_SVG_pinta_por_classe_fill_ou_stroke():
    """No SVG a cor vem de `text-*` + `currentColor`. `fill-x` nao existe.

    O preset do Tailwind estende `textColor`, `backgroundColor` e `borderColor` —
    e NAO `fill` nem `stroke`. Entao `fill-primary` nao emite CSS nenhum, e o SVG
    cai no padrao dele: preenchimento preto e traco nenhum.

    E o mesmo modo de falha de `bg-surface-inverse`, que ja aconteceu no
    compositor da Arena: a classe existe no JSX, nada erra, nada fica vermelho, e
    o estilo simplesmente some. Aconteceu de novo na sala do juri — no tema
    escuro o no central virou um retangulo preto solido, sem texto e sem borda, e
    as linhas de conexao nao apareceram. So o navegador contou.

    `DelphiMark` sempre fez o certo: `fill="currentColor"` com a cor vindo de
    `text-*`. Este teste torna aquilo a regra.

    `fill-none`, `fill-current` e `stroke-current` sao do proprio Tailwind e
    passam.
    """
    permitidos = {"fill-none", "fill-current", "fill-inherit", "fill-transparent",
                  "stroke-none", "stroke-current", "stroke-inherit"}
    padrao = re.compile(r'\b(fill|stroke)-([a-z][a-z0-9-]*)\b')

    ofensores = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        limpo = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        for prefixo, resto in padrao.findall(limpo):
            classe = f"{prefixo}-{resto}"
            if classe in permitidos:
                continue
            # `stroke-width`/`stroke-linecap` sao atributos SVG, nao classes.
            if resto in ("width", "linecap", "linejoin", "dasharray", "opacity"):
                continue
            ofensores.append(f"{arquivo.relative_to(SRC)}: {classe}")

    assert ofensores == [], (
        "classe de cor que o Tailwind nao gera:\n  "
        + "\n  ".join(ofensores)
        + "\n\nNo SVG a cor vem de `text-*` no elemento e `fill=\"currentColor\"` "
        "na forma, como em `DelphiMark`."
    )


def test_a_tela_do_relay_nao_afirma_um_modo_como_se_fosse_O_comportamento():
    """O roteador tem DOIS momentos, e a ordem dos passos muda entre eles.

    A linha embaixo do compositor dizia "the local model answers every turn" —
    verdade no modo `depois` e FALSA no `antes`, onde o juiz decide primeiro e so
    o modelo escolhido gera. E ela estava cravada em ingles dentro do componente,
    fora do dicionario, entao tambem nao traduzia: ficava em ingles no meio de
    uma tela em portugues.

    Dois defeitos numa linha, e os dois invisiveis — a frase esta certa metade do
    tempo, e o idioma so aparece errado para quem troca.
    """
    fonte = (SRC / "features/relay/RelayPage.tsx").read_text(encoding="utf-8")
    limpo = _sem_comentario(fonte)

    assert "answers every turn" not in limpo, (
        "a frase de um dos modos voltou cravada no componente; ela depende do "
        "momento e mora no dicionario (`rodapeAntes` / `rodapeDepois`)"
    )
    assert "t.relay.rodapeAntes" in limpo and "t.relay.rodapeDepois" in limpo, (
        "a tela deixou de escolher a explicacao pelo modo ativo"
    )


def test_shared_ui_nao_crava_STRING_DO_DICIONARIO_PT():
    """Componente do design system nao decide o idioma da aplicacao.

    ## O defeito

    `ErrorState` tinha "Tentar de novo" CRAVADO no JSX — com `useT()` ja chamado
    duas linhas acima e a chave `comum.tentarDeNovo` existindo nos dois idiomas.
    Como ele aparece em nove telas, TODO estado de erro da aplicacao mostrava um
    botao em portugues no modo ingles.

    ## A primeira versao deste teste era VACUA, e vale registrar

    Ela procurava letra acentuada no texto do JSX. "Tentar de novo" nao tem
    acento nenhum: reintroduzi o defeito exato e o teste passou verde. Detector
    que nao pega o caso que o motivou nao vale nada, e verde nao chama atencao.

    A versao que ficou compara com o DICIONARIO: qualquer literal de JSX que seja
    igual a um valor do lado PT e portugues cravado, com ou sem acento. Strings
    iguais nos dois idiomas ficam de fora — "Pull" e ".gguf file" nao se traduzem,
    e acusa-las seria alarme sobre nada.
    """
    fonte = (SRC / "shared/i18n/dicionario.ts").read_text(encoding="utf-8")
    corte_pt = fonte.index("const PT: Dicionario = {")
    literal = re.compile(r'"((?:[^"\\]|\\.){3,})"')

    do_en = set(literal.findall(fonte[:corte_pt]))
    do_pt = set(literal.findall(fonte[corte_pt:]))
    so_em_pt = {v for v in do_pt - do_en if len(v) >= 4 and " " in v}

    ofensores = []
    for arquivo in _fontes("shared/ui") + _fontes("shared/models"):
        limpo = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        for frase in so_em_pt:
            if frase in limpo:
                ofensores.append(f"{arquivo.relative_to(SRC)}: {frase[:45]!r}")

    assert ofensores == [], (
        "string do dicionario PT cravada no design system:\n  "
        + "\n  ".join(ofensores)
        + "\n\nUse a chave: `shared/ui` nao decide o idioma da aplicacao."
    )


def test_uma_tela_nao_pode_IGNORAR_o_dicionario_que_tem():
    """Chave que existe nos dois idiomas e nao e usada por ninguem.

    ## O defeito

    A tela `/probe` (Bench) tinha 51 chaves em `bench`, escritas em INGLES e
    PORTUGUES — alguem fez o trabalho inteiro — e o componente cravava os
    literais em ingles no JSX. Com o idioma em portugues, a tela continuava em
    ingles inteira.

    Nao e "falta traduzir": e traducao pronta, no arquivo, sem consumidor. E o
    detector barato para isso nao e procurar ingles cravado — e conferir se as
    chaves de um namespace tem uso.

    ## O limiar comecou frouxo, e vale registrar

    A primeira versao exigia 60% das chaves usadas. Reintroduzi NOVE literais
    cravados no `bench` e o teste passou verde: com 51 chaves, nove sem uso ainda
    deixam 82%. Um limiar que aceita nove regressoes nao guarda nada.

    Ficou em 90%, que ainda tolera a chave escrita para um estado raro — apagar
    aquela seria pior — mas nao tolera uma tela voltando a cravar texto. Conferido
    reintroduzindo os mesmos nove.

    ## `bench` saiu da lista, e nao por conveniencia

    O Bench foi removido, e com ele o namespace. As chaves que sobreviveram sao
    as que nunca foram dele: as do painel de provedores de juiz, agora em
    `provedoresDeJuiz`. `aptidao` entrou no lugar — e entrar na lista e o que
    impede a seção nova de repetir exatamente o defeito que fechou a antiga.
    """
    fonte = (SRC / "shared/i18n/dicionario.ts").read_text(encoding="utf-8")
    corte = fonte.index("const PT: Dicionario = {")
    en = fonte[:corte]

    tsx = "\n".join(
        _sem_comentario(a.read_text(encoding="utf-8"))
        for a in _fontes("features") + _fontes("app") + _fontes("shared")
    )

    ruins = []
    for namespace in (
        "aptidao",
        "provedoresDeJuiz",
        "juri",
        "procedencia",
        "estudo",
        "chaves",
        "routing",
    ):
        inicio = en.index(f"  {namespace}: {{")
        fim = en.index("\n  },", inicio)
        chaves = re.findall(r"^\s{4}(\w+):", en[inicio:fim], re.M)
        if len(chaves) < 5:
            continue
        usadas = [k for k in chaves if f".{k}" in tsx]
        fracao = len(usadas) / len(chaves)
        if fracao < 0.9:
            nao_usadas = sorted(set(chaves) - set(usadas))
            ruins.append(
                f"{namespace}: {len(usadas)}/{len(chaves)} usadas — sem uso: "
                + ", ".join(nao_usadas[:8])
            )

    assert ruins == [], (
        "namespace com traducao pronta e sem consumidor:\n  "
        + "\n  ".join(ruins)
        + "\n\nA tela provavelmente crava o texto em vez de ler a chave."
    )


def test_a_entrada_nao_afirma_que_LOCAL_nao_pode_julgar():
    """A legenda simplificava ate errar, e a tela de entrada e a primeira frase.

    Ela desenhava o Ollama com `seat: false` e dizia "roda os candidatos, entao
    nao pode julgar". Verdadeiro para o caso DESENHADO — candidatos Qwen, jurado
    Qwen — e falso como REGRA: a lei do painel e sobre FAMILIA, nao sobre local
    versus remoto. Um Llama local julgando candidatos Qwen a satisfaz por inteiro.

    Isto deixou de ser opiniao e virou contradicao: `delphi/familias.py` codifica
    a lei pela familia, `build_backend("ollama", model=...)` monta o assento
    local, e ha teste chamado `test_um_juri_LOCAL_de_familias_distintas_se_sustenta`.
    A plataforma faz o que a propria tela de abertura diz ser impossivel.

    E a legenda errada custa na pior direcao: desencoraja o UNICO caminho que
    permite um estudo completo sem cartao de credito — o que importa mais numa
    ferramenta local e de codigo aberto, onde a maioria de quem baixa nao tem
    credencial de provedor nenhum.
    """
    textos = _sem_comentario(
        (SRC / "app/entrada/textos.ts").read_text(encoding="utf-8")
    )
    dados = _sem_comentario((SRC / "app/entrada/dados.ts").read_text(encoding="utf-8"))

    assert "cannot judge" not in textos and "não pode julgar" not in textos, (
        "a entrada voltou a afirmar que modelo local nao pode julgar; a lei e "
        "sobre familia, e `familias.painel_se_sustenta` e quem a aplica"
    )
    assert '"Ollama",seat:false' not in dados.replace(" ", ""), (
        "o Ollama voltou a aparecer sem assento na tela de entrada"
    )
    assert "regraDoAssento" in textos, (
        "a legenda deixou de dizer a regra (familias distintas) e voltou a "
        "pendurar um aviso num provedor especifico"
    )


def test_o_painel_de_prontidao_nao_mostra_a_FRASE_que_veio_do_servidor():
    """Prosa vinda da API nao tem como ser traduzida.

    ## O defeito

    `/api/study/preflight` devolve `title` e `action` — frases prontas em ingles,
    que existem para o `delphi doctor`, onde nao ha dicionario. O painel usou
    esses campos direto, e apareceu inteiro em INGLES no meio de uma tela em
    portugues: "blocks judge", "Contamination will not be checked", "pairs to
    label" logo abaixo de "Rodar o estudo" e "custa dinheiro".

    ## Por que os outros testes deste arquivo nao pegavam

    `test_shared_ui_nao_crava_STRING_DO_DICIONARIO_PT` compara literais do JSX
    com o dicionario. Aqui nao havia literal nenhum no componente — a string
    chegava pela REDE, que e por onde nenhum teste de string olhava. O mesmo
    defeito, por uma porta sem tranca.

    ## A regra

    A resposta traz `code` e `data`; a frase e montada aqui, no idioma ativo.
    """
    fonte = (SRC / "features/runs/Prontidao.tsx").read_text(encoding="utf-8")
    limpo = _sem_comentario(fonte)

    for campo in ("c.title", "c.action", ".title}", ".action}"):
        assert campo not in limpo, (
            f"o painel voltou a exibir `{campo}` — prosa do servidor nao "
            "traduz. Use `code` + `data` e o dicionario (`t.prontidao`)."
        )

    assert "useT()" in limpo, "o painel precisa do dicionario para ter idioma"
    assert "t.prontidao" in limpo or "= t.prontidao" in limpo, (
        "as frases do painel moram em `prontidao` no dicionario"
    )


def test_o_bloco_de_prontidao_existe_nos_DOIS_idiomas():
    """Chave so em EN faria o painel cair para `undefined` no modo portugues.

    O `tsc` ja pega isso porque `Dicionario` e `typeof EN` — este teste existe
    para a mensagem: quando falha, ele diz QUAL bloco faltou, em vez de um erro
    de tipo a trinta linhas de distancia.
    """
    fonte = (SRC / "shared/i18n/dicionario.ts").read_text(encoding="utf-8")
    corte = fonte.index("const PT: Dicionario = {")

    assert "prontidao: {" in fonte[:corte], "falta o bloco `prontidao` em EN"
    assert "prontidao: {" in fonte[corte:], "falta o bloco `prontidao` em PT"


def test_nenhuma_tela_escreve_a_INTERPOLACAO_dentro_das_aspas():
    """`"{t.relay.notaLocal}"` renderiza as chaves na tela.

    Alguem escreveu a interpolacao DENTRO da string, e o resultado apareceu para
    o usuario com chave e caminho a mostra — no estado vazio do Relay, que e a
    primeira coisa que se ve naquela tela.

    Os outros testes deste arquivo comparam literal do JSX com o dicionario, e
    este caso escapava dos dois: a string NAO esta no dicionario (entao nao
    parece portugues cravado) e NAO e ingles cravado (entao nao parece texto
    esquecido). Parece codigo, e por isso ninguem leu duas vezes.
    """
    ofensores = []
    for caminho in SRC.rglob("*.tsx"):
        limpo = _sem_comentario(caminho.read_text(encoding="utf-8"))
        for achado in re.finditer(r'"\{\s*t\.[\w.]+\s*\}"', limpo):
            ofensores.append(f"{caminho.relative_to(SRC)}: {achado.group(0)}")

    assert ofensores == [], (
        "interpolacao escrita dentro das aspas — isto vai para a tela com as "
        "chaves visiveis:\n  " + "\n  ".join(ofensores)
    )


#: Comentario de bloco e de linha. NAO come template literal, ao contrario de
#: `_COMENTARIO`: o dicionario escreve boa parte das frases dentro de crases —
#: `${formatado} run with no curve.` — e um detector de jargao que apagasse as
#: crases ficaria cego justamente onde a frase e montada.
_SO_COMENTARIO = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)

#: O jargao nos dois idiomas. `deferimento` e a traducao que a tela chegou a
#: usar, e ela nao e melhor que o original — e o mesmo conceito pedindo a mesma
#: nota de rodape.
_JARGAO = re.compile(r"deferral|deferimento", re.I)


def test_a_palavra_DEFERRAL_nao_chega_na_INTERFACE():
    """Jargao da literatura nao e nome de coisa na tela.

    ## O defeito

    A tela dizia "Deferral curve" / "Curva de deferral", e a resposta de quem a
    usou foi literal: *"eu nem sei o que e deferral"*. A palavra nomeia, na
    literatura, a curva de qualidade contra fracao escalada — e na interface ela
    e um pedagio: quem le precisa traduzir antes de olhar, e quem nao consegue
    traduzir desiste do numero inteiro.

    A pergunta que a tela responde e "quanto isso economiza, e quanto custa em
    qualidade?". "Escalar" ja e o verbo do eixo, do limiar e do selo do turno,
    entao a curva passou a se chamar pelo mesmo verbo.

    ## O que este teste NAO proibe

    `deferral_curve` e o nome na literatura e continua no codigo: `deferral.py`,
    `deferral.json`, a rota `/api/runs/{id}/deferral`, o componente
    `DeferralChart`, o campo `has_deferral`. Trocar identificador nao ajuda
    ninguem a ler a tela, e faria o codigo divergir do artigo que ele
    implementa.

    O que se protege e o que a PESSOA le: valor do dicionario, texto de JSX e
    string de atributo. A fronteira e essa, e ela e verificavel.
    """
    ofensores = []

    # 1. O dicionario: nem chave nem valor. As chaves entram porque `t.routing.
    # curvaDeDeferral` com o valor "Escalation curve" e uma armadilha montada
    # para o proximo a mexer aqui.
    fonte = (SRC / "shared/i18n/dicionario.ts").read_text(encoding="utf-8")
    for linha in _SO_COMENTARIO.sub("", fonte).splitlines():
        if _JARGAO.search(linha):
            ofensores.append(f"shared/i18n/dicionario.ts: {linha.strip()[:70]!r}")

    # 2. As telas: texto entre tags e string de atributo. `import ... from
    # "./components/DeferralChart"` fica de fora — caminho de modulo nao e
    # texto de interface.
    texto_de_jsx = re.compile(r">([^<>{}]+)<")
    atributo = re.compile(r'=\s*"([^"]*)"')
    for caminho in sorted(SRC.rglob("*.tsx")):
        limpo = _SO_COMENTARIO.sub("", caminho.read_text(encoding="utf-8"))
        visivel = [
            m.group(1)
            for linha in limpo.splitlines()
            if not linha.lstrip().startswith("import")
            for m in list(texto_de_jsx.finditer(linha)) + list(atributo.finditer(linha))
        ]
        for trecho in visivel:
            if _JARGAO.search(trecho):
                ofensores.append(f"{caminho.relative_to(SRC)}: {trecho.strip()[:70]!r}")

    assert ofensores == [], (
        "jargao na interface — 'deferral' nao diz nada para quem abre a tela:\n  "
        + "\n  ".join(ofensores)
        + "\n\nEm portugues, 'escalonamento'/'escalar'; em ingles, 'escalation'. "
        "O nome da literatura continua valendo no codigo e nos arquivos."
    )


def test_o_detector_de_jargao_pega_a_frase_que_o_motivou():
    """Meta-teste: um detector que nao pega o caso de origem nao vale nada.

    A primeira versao deste arquivo tem um registro do mesmo erro — um teste de
    portugues cravado que procurava acento, e "Tentar de novo" nao tem acento
    nenhum. Verde nao chama atencao, entao o detector se verifica aqui.
    """
    assert _JARGAO.search('curvaDeDeferral: "Deferral curve"')
    assert _JARGAO.search("a curva de deferimento varre")
    assert _JARGAO.search('<h2 className="x">Deferral curve</h2>')
    # E nao pode acusar o que ele nao proibe:
    assert not _JARGAO.search("Curva de escalonamento")
    assert not _JARGAO.search("fraction escalated to the remote model")


#: As classes de FUNDO que o preset semantico deliberadamente NAO gera.
#:
#: `design-preset.js` separa os eixos — texto, superficie, borda — e explica por
#: que: "uma chave `primary` em `colors` geraria `bg-primary` valendo a cor de
#: TEXTO primaria. Utilitario que existe e nao quer dizer nada e pior que
#: utilitario que falta — alguem vai usa-lo."
_BG_FANTASMA = ("primary", "secondary", "tertiary", "muted", "default", "strong")


def test_nenhuma_tela_pinta_FUNDO_com_classe_que_o_preset_nao_gera():
    """Classe de cor inexistente nao quebra nada — ela some.

    ## O defeito, e ele estava embarcado

    O `RoutingTape` marcava a troca de destino com `bg-primary`, o `RouteCard`
    desenhava a LINHA DO LIMIAR — o "nulo" daquele grafico — com `bg-primary`, o
    `PipelineRail` ligava os estagios com `bg-default`/`bg-strong`, e o
    `RelayPage` desenhava os filetes da passagem de bastao com `bg-default`.
    Nenhuma dessas classes existe: `backgroundColor` no preset so tem `page`,
    `card`, `sunken`, `raised`, `pressed`, `inverse`.

    O Tailwind nao emite as regras, o navegador nao aplica nada, e o elemento
    fica de 1px transparente. **A linha de referencia do grafico de decisao do
    roteador estava invisivel**, e ninguem viu — porque o modo de falha de uma
    classe que nao existe e a ausencia, nao o erro.

    O preset previu exatamente isso por escrito e escolheu nao gerar os
    utilitarios. Este teste e a outra metade da decisao: previsao sem
    verificacao e so um comentario.

    A cor de texto como FUNDO existe legitimamente — um filete da cor da tinta
    principal. A forma correta e `bg-[color:var(--text-primary)]`, que e a mesma
    ja usada por `border-[color:var(--text-primary)]` na fita.
    """
    ofensores = []
    for caminho in sorted(SRC.rglob("*.tsx")):
        limpo = _sem_comentario(caminho.read_text(encoding="utf-8"))
        for nome in _BG_FANTASMA:
            # Fronteira a esquerda para nao pegar `hover:bg-...` inexistente
            # como se fosse outra coisa, e a direita para nao pegar
            # `bg-default-something` de um preset futuro.
            if re.search(rf"(?<![\w-])bg-{nome}(?![\w-])", limpo):
                ofensores.append(f"{caminho.relative_to(SRC)}: bg-{nome}")

    assert ofensores == [], (
        "classe de FUNDO que o Tailwind nao gera — o elemento fica invisivel:\n  "
        + "\n  ".join(sorted(set(ofensores)))
        + "\n\n`backgroundColor` no preset tem page/card/sunken/raised/pressed/"
        "inverse. Para pintar com uma cor de texto ou de borda, use a forma "
        "explicita: `bg-[color:var(--text-primary)]`."
    )


# ── A CONVERSA QUE SOBREVIVE AO F5 ──────────────────────────────────────────
#
# A spec de armazenamento define o MVP como "uma conversa de Arena ou Relay
# sobrevive a um F5". Gravar era METADE: os turnos passaram a ir para o Postgres
# com `route` e `delivered_by`, a tela de Conversas mostrava tudo, e recarregar
# `/arena` ou `/routing` abria a tela VAZIA — com a conversa intacta a uma
# consulta de distancia e nenhum caminho de volta para dentro dela.
#
# Os testes abaixo afirmam as propriedades da retomada que sobrevivem a leitura
# da fonte. O que eles nao alcancam — que a fita re-etiqueta os turnos retomados
# quando o limiar se move — foi verificado no navegador, nos dois idiomas.

_HOOKS_DE_CONVERSA = {
    "arena": SRC / "features/arena/useArena.ts",
    "relay": SRC / "features/relay/useRelay.ts",
}


def test_as_duas_telas_de_conversa_retomam_a_conversa_gravada():
    """Arena e Roteamento leem a conversa mais recente do PROPRIO tipo.

    O `kind` errado e o defeito silencioso obvio aqui: `/arena` oferecendo uma
    conversa de roteamento retomaria turnos com `route` gravado dentro de uma
    tela que nao tem limiar, e `/routing` oferecendo uma de arena retomaria
    turnos sem nota nenhuma — a fita inteira em "pendente". Nenhum dos dois
    levanta erro, e os dois parecem tela quebrada sem dizer por que.

    O leitor mora em `shared/lib/conversas.ts` e nao numa das features: tres
    telas leem turno gravado — estas duas e a de Conversas —, e
    `features/a -> features/b` e proibido. A regra geral ja tem teste; este
    afirma que a retomada acontece, e com o tipo certo.
    """
    for kind, caminho in _HOOKS_DE_CONVERSA.items():
        fonte = _sem_comentario(caminho.read_text(encoding="utf-8"))
        assert "conversaParaRetomar" in fonte, (
            f"{caminho.name} nao busca a conversa gravada: a tela volta vazia "
            "depois de um F5, que e exatamente o defeito"
        )
        assert f'conversaParaRetomar("{kind}")' in fonte, (
            f"{caminho.name} nao pede o kind `{kind}` — a tela ofereceria a "
            "conversa da OUTRA"
        )
        # O id da conversa e adotado do servidor, senao o turno seguinte cria
        # uma conversa nova e a retomada vira uma copia visual do passado.
        assert "retomada.conversa.id" in fonte, (
            f"{caminho.name} retoma os turnos e nao adota o id da conversa: o "
            "proximo turno cairia fora dela"
        )


def test_o_turno_retomado_do_roteador_traz_a_NOTA_do_juiz():
    """Sem `route` no turno retomado, o limiar retroativo morre em silencio.

    E o recurso mais convincente da tela: mover o corte reclassifica a conversa
    inteira — fita, cartao de cada turno e a linha de resumo — por
    `nota < limiar` sobre o que JA esta em disco, sem gerar nada. A nota vem
    gravada em `route` (`Decisao.to_dict()` mais `predicted`), e um turno
    remontado sem ela desenharia celulas "pendente" e uma conta de zero turnos,
    com a tela parecendo inteira.

    O cast e proibido pela mesma razao: `bruta as Rota` sobre o que chega do fio
    faria `escalate: undefined` virar falso, e a conversa retomada apareceria
    toda em "local" — uma afirmacao sobre o roteador, e falsa.
    """
    fonte = _sem_comentario(
        (SRC / "features/relay/useRelay.ts").read_text(encoding="utf-8")
    )

    assert "rotaGravada(gravado.route)" in fonte, (
        "o turno retomado nao le `route`: a fita e a conta do limiar ficariam "
        "sobre turnos sem nota"
    )
    assert "as Rota" not in fonte, (
        "cast no lugar de validacao campo por campo — `escalate: undefined` "
        "viraria `false` e a conversa retomada apareceria inteira em local"
    )
    # O momento sai de `predicted`, que so existe no modo `antes`. Fixar um
    # padrao poria o cartao do roteador depois de uma resposta local que nunca
    # correu.
    assert "predicted" in fonte, (
        "o turno retomado perdeu `predicted`, que e a evidencia de qual momento "
        "decidiu aquele turno"
    )

    # E o controle adota o limiar do ultimo turno decidido: parado no padrao do
    # perfil, uma conversa retomada nasceria com o selo `simulacao` sobre a
    # unica coisa que de fato aconteceu.
    pagina = _sem_comentario(
        (SRC / "features/relay/RelayPage.tsx").read_text(encoding="utf-8")
    )
    assert "limiarRetomado" in pagina, (
        "o controle nao adota o limiar gravado, e a conversa retomada nasce "
        "carimbada de simulacao"
    )


def test_retomar_e_uma_OFERTA_e_nao_acontece_sozinho():
    """Retomar sozinho erra na direcao que deixa marca.

    As duas opcoes custam o mesmo clique quando erram — o lixo comeca uma
    conversa nova, o botao continua a antiga. O que nao e simetrico e a
    consequencia: retomar sozinho e errar emenda o proximo turno numa conversa
    de ontem EM DISCO, e a tela de Conversas passa a mostrar duas sessoes
    coladas numa so. E o mesmo defeito que o comentario do `reset` ja teme,
    chegando pela porta da frente.

    O segundo argumento e o estado vazio: na Arena ele carrega os cenarios, e no
    Roteamento ele e a `Abertura` que explica local, juiz e remoto. Retomar
    automaticamente apagaria os dois em toda montagem.

    A forma verificavel: os hooks nao chamam `retomar` — quem chama e o convite,
    no clique.
    """
    for caminho in _HOOKS_DE_CONVERSA.values():
        fonte = _sem_comentario(caminho.read_text(encoding="utf-8"))
        assert "retomar()" not in fonte, (
            f"{caminho.name} chama `retomar()` por conta propria: a tela passou "
            "a retomar sozinha, e o proximo turno cai na conversa antiga sem "
            "ninguem ter pedido"
        )
        # O convite nao volta depois do "nao". Duas ocorrencias: a do `retomar`
        # (o convite cumpriu o papel) e a do `reset` (o clique no lixo E a
        # resposta "nao").
        assert fonte.count('setRetomada({ estado: "vazia" })') >= 2, (
            f"{caminho.name}: limpar a conversa deixa o convite voltar, "
            "oferecendo exatamente o que a pessoa acabou de dispensar"
        )

    for pagina in ("features/arena/ArenaPage.tsx", "features/relay/RelayPage.tsx"):
        fonte = _sem_comentario((SRC / pagina).read_text(encoding="utf-8"))
        assert "ConviteDeRetomada" in fonte, (
            f"{pagina} nao oferece a retomada: os dados sobrevivem e a tela nao"
        )


def test_a_bolha_retomada_prefere_os_digests_GRAVADOS():
    """Ao vivo a bolha deriva do rastro; retomada, ela le o que foi gravado.

    Sao duas fontes para a mesma coisa, e cada uma vale no seu momento.
    Enquanto o turno acontece nao existe registro nenhum, e o digest so existe
    dentro do retorno da ferramenta (`digestsDeResultados`). Depois de gravado,
    `answers[].assets` e melhor: e a lista que o servidor derivou e que a
    auditoria usa, ordenada e sem repeticao nos DOIS backends do store, e
    sobrevive a um `tool_calls` podado.

    Derivar do rastro tambem no turno retomado deixaria a conversa gravada
    mostrando menos fotos que a mesma conversa ao vivo, sem nada dizer que
    faltou pedaco.
    """
    esperado = {
        "features/arena/components/Arena.tsx": "answer.assets ??",
        "features/relay/RelayPage.tsx": "resposta.assets ??",
    }
    for caminho, trecho in esperado.items():
        fonte = _sem_comentario((SRC / caminho).read_text(encoding="utf-8"))
        assert trecho in fonte, (
            f"{caminho} ignora os digests gravados: as fotos do historico "
            "retomado sumiriam se o rastro nao vier inteiro"
        )
        # A derivacao continua, porque ela e a unica fonte ao vivo.
        assert "digestsDeResultados" in fonte, (
            f"{caminho} perdeu a derivacao do rastro, que e a unica fonte "
            "enquanto a resposta esta sendo transmitida"
        )


def test_o_turno_que_falhou_APARECE_e_nao_vira_contexto():
    """Resposta gravada com `error` e dado, e as duas metades tem lados opostos.

    Ela APARECE: esconder o turno faria a transcricao afirmar que a pergunta
    nunca foi feita — e ela foi, custou a geracao, e no Roteamento ela tem
    `route` gravado, que entra na conta do limiar retroativo.

    E ela NAO vira contexto: o texto de uma falha nao e fala de modelo nenhum, e
    manda-lo como `assistant` no turno seguinte poria palavras na boca do modelo
    — o mais caro dos dois defeitos, porque muda a resposta seguinte e nao so a
    leitura.

    A regra e a do store (`_resposta_entregue`): a PERGUNTA entra sempre, e a
    resposta so quando tem texto e nao tem erro.
    """
    fonte = _sem_comentario(
        (SRC / "shared/lib/conversas.ts").read_text(encoding="utf-8")
    )
    assert "a.error === null && a.text" in fonte, (
        "o historico deixou de filtrar a resposta que falhou: o texto de erro "
        "iria ao modelo como se fosse fala dele"
    )
    assert 'role: "user"' in fonte, (
        "a pergunta do turno que falhou nao entra no historico, e o modelo "
        "recebe uma conversa em que ela nunca foi feita"
    )

    # E o erro chega na tela, nas duas telas.
    assert "error: gravada.error" in _sem_comentario(
        (SRC / "features/relay/useRelay.ts").read_text(encoding="utf-8")
    ), "o roteador remonta o turno sem o erro gravado"
    assert "error: resposta.error" in _sem_comentario(
        (SRC / "features/arena/useArena.ts").read_text(encoding="utf-8")
    ), "a arena remonta o turno sem o erro gravado"


# ── as URLs internas resolvem ───────────────────────────────────────────────

#: `<Link to="…">` e `navegar("…")` com destino literal e absoluto. Destino
#: montado com template (`` `/runs/${id}` ``) fica de fora de proposito: o
#: prefixo dele e o que se pode conferir, e conferir prefixo daria falso
#: positivo em toda rota com parametro.
_DESTINO = re.compile(r"""(?:to|navegar|navigate)[=\(]\s*["'](/[^"'${]*)["']""")


def _rotas_declaradas() -> set[str]:
    """Todo `path:` de `routes.tsx`, normalizado para caminho absoluto."""
    fonte = (SRC / "app" / "routes.tsx").read_text(encoding="utf-8")
    rotas = set()
    for caminho in re.findall(r"""path:\s*["']([^"']+)["']""", fonte):
        if caminho == "*":
            continue
        rotas.add("/" + caminho.strip("/") if caminho != "/" else "/")
    return rotas


def _casa(destino: str, rotas: set[str]) -> bool:
    """O destino bate com alguma rota, tratando `:param` como coringa."""
    partes = destino.strip("/").split("/") if destino != "/" else [""]
    for rota in rotas:
        alvo = rota.strip("/").split("/") if rota != "/" else [""]
        if len(alvo) != len(partes):
            continue
        if all(a.startswith(":") or a == p for a, p in zip(alvo, partes)):
            return True
    return False


def test_todo_link_interno_aponta_para_uma_rota_que_existe():
    """Um `to=` que nao casa com rota nenhuma cai no `*` e vira "esta pagina nao
    existe" — sem erro de compilacao, sem aviso, sem teste.

    Foi assim que `to="/store"` sobreviveu em DUAS telas depois de a rota virar
    `/config/storage`. E ele aparecia no pior lugar possivel: no estado de erro
    do armazenamento, que e exatamente o momento em que a pessoa precisa chegar
    a tela de configurar o armazenamento.
    """
    rotas = _rotas_declaradas()
    assert "/models" in rotas, "o leitor de rotas parou de achar as rotas"

    quebrados = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        if arquivo.name == "routes.tsx":
            continue
        fonte = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        for destino in _DESTINO.findall(fonte):
            # Rota externa da API ou download: nao e navegacao do react-router.
            if destino.startswith("/api/"):
                continue
            if not _casa(destino.split("?")[0], rotas):
                quebrados.append(f"{arquivo.relative_to(SRC)} -> {destino}")

    assert not quebrados, "link interno para rota inexistente: " + "; ".join(
        sorted(quebrados)
    )


# ── os efeitos de movimento ─────────────────────────────────────────────────
#
# Quatro bibliotecas desenham movimento nesta interface: o orbe de pontos, o
# feixe de borda, o metal liquido e a gota do seletor. As tres primeiras tem um
# `theme="auto"` que le `prefers-color-scheme` — o tema do SISTEMA —, e o Delphi
# tem o proprio seletor de tema. Usa-las direto numa tela e o caminho para o
# efeito desenhar para o fundo errado, e o modo de falha e o de sempre: nada
# quebra, a tela so fica um pouco errada.

_EFEITOS = ("thinking-orbs", "border-beam", "metal-fx", "liquid-gooey")

#: `import ... from "pacote"` que NAO seja `import type`. O tipo nao traz
#: runtime nem tema — `OrbState` no `PipelineRail` e legitimo.
_IMPORT_DE_VALOR = re.compile(
    r"""^\s*import\s+(?!type\b)[^;]*?["']({})["']""".format("|".join(_EFEITOS)),
    re.M,
)


def test_efeito_de_movimento_nao_entra_direto_numa_tela():
    """As bibliotecas de efeito entram por `shared/ui`, e so por la.

    O involucro (`shared/ui/Efeitos.tsx`) resolve tres coisas que a biblioteca
    sozinha nao tem como saber: qual e o tema do Delphi (a classe do `<html>`,
    nao o `prefers-color-scheme`), se o efeito esta sobre a pagina ou sobre uma
    superficie INVERTIDA — onde o fundo e o oposto do tema —, e se a pessoa
    pediu menos movimento.

    Uma tela que importe `metal-fx` direto pula os tres de uma vez.
    """
    donos = {"shared/ui/Efeitos.tsx", "shared/ui/SegmentedControl.tsx"}
    ofensores = []
    for arquivo in _fontes("features") + _fontes("app") + _fontes("shared"):
        rel = str(arquivo.relative_to(SRC))
        if rel in donos:
            continue
        limpo = _sem_comentario(arquivo.read_text(encoding="utf-8"))
        for achado in _IMPORT_DE_VALOR.findall(limpo):
            ofensores.append(f"{rel}: {achado}")

    assert ofensores == [], (
        "biblioteca de efeito importada direto numa tela:\n  "
        + "\n  ".join(sorted(set(ofensores)))
        + "\n\nUse `Orbe`, `Feixe`, `Metal` ou `TextoMetalico` de `shared/ui`: "
        "eles prendem o efeito ao tema do Delphi e ao movimento reduzido."
    )


def test_o_detector_de_efeito_solto_nao_acusa_o_import_de_TIPO():
    """Meta-teste: `import type` e legitimo e nao pode ser acusado."""
    assert _IMPORT_DE_VALOR.findall('import { MetalFx } from "metal-fx";')
    assert _IMPORT_DE_VALOR.findall('import BorderBeam from "border-beam";')
    assert not _IMPORT_DE_VALOR.findall(
        'import type { OrbState } from "thinking-orbs";'
    )


def test_o_texto_metalico_zera_o_espacamento_entre_letras():
    """O metal e o texto desenhado num `<canvas>`, e o canvas HERDA o
    `letter-spacing` do CSS em volta.

    A biblioteca zera o espacamento no `span` que ela renderiza, mas o canvas da
    mascara e IRMAO desse span, nao filho: ele herda do titulo. Com
    `tracking-tight` (-0,5px) no `h1`, as letras de metal sairam 12px mais
    estreitas que as do DOM numa frase de 24 caracteres — o titulo aparecia duas
    vezes, uma por cima da outra, levemente deslocado.

    Nada errou: nem o `tsc`, nem o build, nem os outros testes. So o screenshot
    contou. O involucro zera o espacamento no elemento que envolve o metal.
    """
    fonte = (SRC / "shared/ui/Efeitos.tsx").read_text(encoding="utf-8")
    assert 'letterSpacing: "normal"' in fonte, (
        "o involucro do texto metalico parou de zerar o espacamento entre "
        "letras; com `tracking-tight` em volta, a mascara do metal desalinha "
        "e o titulo aparece duplicado"
    )


def test_o_favicon_usa_a_marca_do_delphi_e_um_caminho_versionado():
    """O Chrome guarda favicon por URL por muito tempo, inclusive no localhost."""
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    caminho = ROOT / "frontend" / "public" / "delphi-favicon-v3.svg"

    assert '/static/delphi-favicon-v3.svg' in html
    assert caminho.is_file()
    svg = caminho.read_text(encoding="utf-8")
    assert 'rx="6"' in svg, "falta o ladrilho arredondado da marca"
    assert svg.count("<circle") == 6, "a marca perdeu os cinco assentos ou o ponto"
