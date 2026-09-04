"""O que acontece se eu rodar este estudo agora — respondido ANTES de gastar.

## Por que este modulo existe

Cada portao do Delphi esta certo. Recusar um run que se declara limpo sem ter
checado contaminacao e a coisa correta a fazer; exigir pre-registro antes de
mostrar resultado e o que separa medicao de pesca de resultado.

O problema nunca foi um portao. Foi que eles sao descobertos **em serie, um por
tentativa, sempre na forma de recusa**: voce digita, ele nega, voce aprende uma
regra, digita de novo, ele nega outra. Ninguem mostra o mapa — a pessoa o desenha
batendo em cada parede, e cada parede custa uma ida ao terminal.

E o mais caro: **a plataforma ja sabe tudo isso antes de a pessoa digitar.** Ela
sabe que o Ollama esta parado, que nao ha arquivo de `training-ids`, e que os dois
modelos apontam para o mesmo peso. Nao faltou informacao — faltou dizer enquanto
ainda dava para agir.

Este modulo diz tudo de uma vez.

## A decisao central: fato e JUIZO sao separados

Tudo aqui e **puro**. `avaliar()` recebe fatos ja coletados — a lista de modelos
do Ollama, as credenciais, o perfil — e devolve o veredito. Quem toca rede e
disco e `coletar()`, que nao decide nada.

A divisao nao e estetica. A logica que importa e "o que isto significa para
quem vai gastar GPU", e ela precisa ser testavel sem Ollama no ar, sem chave de
API e sem banco. Se `avaliar` fizesse uma chamada HTTP, o teste do aviso mais
importante deste arquivo — dois modelos com o mesmo digest — dependeria de um
servidor rodando.

## A gravidade e por ETAPA, e isso muda a resposta

Um problema que impede `judge` NAO impede `generate`. Tratar os dois como
"bloqueado" mandaria a pessoa resolver credencial de juiz antes de comecar a
gerar — que leva horas e nao precisa de credencial nenhuma.

Por isso cada checagem carrega a etapa que ela trava. Sem credencial de jurado
voce ainda pode (e deve) rodar o `generate` hoje e resolver a chave enquanto a
GPU trabalha.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "Checagem",
    "Orcamento",
    "Prontidao",
    "avaliar",
    "coletar_modelos_do_ollama",
    "credenciais_configuradas",
    "orcar",
]

#: As gravidades, em ordem de urgencia.
#:
#: A distincao entre `impede` e `decida` e a correcao mais importante deste
#: modulo, e ela apareceu olhando a primeira saida real: com os dois portoes
#: pendentes, o resumo dizia "da para rodar agora: nada" — o que e falso e
#: desanimador. Ollama fora do ar e ambiente QUEBRADO, e nao ha o que escolher.
#: Contaminacao sem checar e uma ESCOLHA entre run publicavel e run
#: exploratorio, e ela ja esta na mao de quem le.
#:
#: Confundir as duas e exatamente o erro que este arquivo existe para corrigir:
#: apresentar uma decisao como impedimento faz a pessoa procurar o que consertar
#: quando nao ha nada quebrado.
#:
#: `avisa` NAO e "impede fraco": e um estudo que VAI rodar e produzir numero, e o
#: numero nao vai medir o que a pessoa acha que mede. Esse e o caso mais caro de
#: todos, porque falha sem sintoma — por isso ele aparece, e nao e silenciado.
IMPEDE = "impede"
DECIDA = "decida"
AVISA = "avisa"
OK = "ok"

_ORDEM = {IMPEDE: 0, DECIDA: 1, AVISA: 2, OK: 3}


@dataclass(frozen=True)
class Checagem:
    """Uma resposta a uma pergunta que custaria uma tentativa para descobrir."""

    codigo: str
    gravidade: str
    titulo: str
    #: O comando ou a decisao. `None` so quando nao ha o que fazer (gravidade
    #: `ok`) — um problema sem acao seria reclamacao, nao diagnostico.
    acao: str | None = None
    #: Qual passo do pipeline isto trava. `None` = nao trava nenhum.
    etapa: str | None = None
    #: Os DADOS por tras do titulo — nomes de modelo, contagens, evidencia.
    #:
    #: Existe porque `titulo` e uma frase pronta em ingles, e a interface do
    #: Delphi e traduzida. Mandar prosa pela API fazia o painel aparecer em
    #: ingles no meio de uma tela em portugues: a tela nao tinha como traduzir
    #: uma frase ja montada.
    #:
    #: Com `codigo` + `dados`, quem apresenta escolhe o idioma. O `titulo`
    #: continua existindo para o TERMINAL, que nao tem dicionario.
    dados: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Orcamento:
    """O tamanho do estudo, antes do botao.

    Contado, nunca estimado por amostragem: os numeros saem da aritmetica do
    perfil, que e conhecida. `geracoes` custa GPU (tempo, recuperavel);
    `chamadas_de_juiz` costuma custar dinheiro (nao recuperavel), e por isso os
    dois nunca sao somados num total unico.
    """

    casos: int
    geracoes: int
    chamadas_de_juiz: int
    #: Quantos pares vao para a anotacao humana. E trabalho SEU, e some das
    #: contas quando so se olha GPU e API.
    pares_para_anotar: int


@dataclass(frozen=True)
class Prontidao:
    checagens: list[Checagem] = field(default_factory=list)
    orcamento: Orcamento | None = None

    @property
    def impedimentos(self) -> list[Checagem]:
        return [c for c in self.checagens if c.gravidade == IMPEDE]

    @property
    def decisoes(self) -> list[Checagem]:
        return [c for c in self.checagens if c.gravidade == DECIDA]

    @property
    def avisos(self) -> list[Checagem]:
        return [c for c in self.checagens if c.gravidade == AVISA]

    def pode_rodar(self, etapa: str) -> bool:
        """Nada QUEBRADO trava esta etapa.

        Decisao pendente nao conta: `--allow-uncontaminated` esta a um argumento
        de distancia, e nao ha o que consertar. Contar decisao como impedimento
        fazia o resumo dizer "da para rodar agora: nada" com o ambiente inteiro
        de pe.

        `etapa=None` numa checagem significa "nao trava nada", e por isso nao
        entra na conta — senao um aviso global tornaria tudo impossivel.
        """
        return not any(c.etapa == etapa for c in self.impedimentos)

    def decisoes_de(self, etapa: str) -> list[Checagem]:
        """As escolhas pendentes desta etapa. Nao sao defeito; sao bifurcacao."""
        return [c for c in self.decisoes if c.etapa == etapa]


def orcar(
    *,
    casos: int,
    n_samples: int,
    modelos: int,
    jurados: int,
    swap: bool,
    gold_fraction: float,
) -> Orcamento:
    """A aritmetica do estudo.

    **O swap DOBRA o juiz, e essa e a linha que surpreende.** Cada par e julgado
    nas duas ordens para medir vies de posicao, entao um juri de 3 com swap sao 6
    chamadas por unidade — nao 3. Quem orca sem isso erra por um fator 2 e
    descobre na fatura.
    """
    unidades = casos * n_samples
    return Orcamento(
        casos=casos,
        geracoes=unidades * modelos,
        chamadas_de_juiz=unidades * jurados * (2 if swap else 1),
        pares_para_anotar=round(casos * gold_fraction),
    )


def avaliar(
    *,
    perfil,
    casos: int,
    modelos: list,
    modelos_no_ollama: dict[str, str] | None,
    credenciais: dict[str, bool],
    tem_training_ids: bool,
    tem_preregistro: bool,
    incompatibilidades_modelos: list[str] | None = None,
    falhas_modelos: list[str] | None = None,
) -> Prontidao:
    """O veredito, a partir de fatos ja coletados.

    `modelos_no_ollama` mapeia nome -> digest. `None` quer dizer **Ollama nao
    respondeu** — que e diferente de "respondeu e nao tem nada". Um dicionario
    vazio faria as duas situacoes parecerem a mesma, e a acao e outra: uma pede
    `ollama serve`, a outra pede `ollama pull`.
    """
    checagens: list[Checagem] = []

    checagens.extend(_checar_ollama(modelos, modelos_no_ollama))
    checagens.extend(
        _checar_modelos_identicos(
            modelos,
            modelos_no_ollama,
            design=getattr(perfil, "design", "comparison"),
        )
    )
    checagens.extend(_checar_jurados(perfil, credenciais))
    checagens.extend(_checar_portoes(tem_training_ids, tem_preregistro))
    if falhas_modelos:
        checagens.append(
            Checagem(
                codigo="modelos-ilegiveis",
                gravidade=IMPEDE,
                titulo="One or more model files could not be read",
                acao=" ".join(falhas_modelos),
                dados={"problemas": list(falhas_modelos)},
                etapa="generate",
            )
        )
    # Arquiteturas, quantizacoes ou templates diferentes continuam sendo uma
    # informacao metodologica essencial, mas nao tornam uma comparacao
    # DESCRITIVA de respostas invalida. O que elas impedem e a inferencia
    # causal estreita de que a diferenca foi produzida pelo treinamento.
    if incompatibilidades_modelos:
        checagens.append(
            Checagem(
                codigo="modelos-incompativeis",
                gravidade=AVISA,
                titulo="The model seats differ beyond training",
                acao=" ".join(incompatibilidades_modelos),
                dados={"problemas": list(incompatibilidades_modelos)},
                etapa=None,
            )
        )

    orcamento = orcar(
        casos=casos,
        n_samples=perfil.n_samples,
        modelos=len(perfil.model_keys),
        jurados=len(perfil.jurors),
        swap=perfil.swap,
        gold_fraction=perfil.gold_fraction,
    )

    checagens.sort(key=lambda c: (_ORDEM.get(c.gravidade, 9), c.codigo))
    return Prontidao(checagens=checagens, orcamento=orcamento)


# ── coleta de fatos: o unico lugar deste modulo que toca rede e disco ───────


async def coletar_modelos_do_ollama(base_url: str | None = None) -> dict[str, str] | None:
    """`{nome: digest}`, ou `None` quando o Ollama nao respondeu.

    Devolve o DIGEST e nao so o nome porque e ele que prova que dois assentos
    carregam o mesmo peso — `ollama list` mostra dois nomes e um ID so, e e essa
    coluna que ninguem olha.

    `None` em vez de excecao: prontidao e um relatorio, e um relatorio que
    levanta na primeira pergunta ruim nao responde as outras nove. Ollama fora do
    ar e uma linha do relatorio, nao o fim dele.
    """
    import httpx

    from delphi_app.runtime.ollama import DEFAULT_BASE_URL

    try:
        async with httpx.AsyncClient(base_url=base_url or DEFAULT_BASE_URL, timeout=3) as c:
            resp = await c.get("/api/tags")
            resp.raise_for_status()
            return {m["name"]: m.get("digest", "") for m in resp.json().get("models", [])}
    except Exception:  # noqa: BLE001 — qualquer falha aqui e "nao respondeu"
        return None


def credenciais_configuradas() -> dict[str, bool]:
    """`{provedor: tem_chave}`. **Nunca o valor da chave.**

    A regra da plataforma e que credencial entra e nao volta. Aqui so interessa
    a existencia, que e o que decide se o `judge` pode rodar.
    """
    from delphi_app import credenciais

    resultado = {s.provider: s.configured for s in credenciais.situacao()}

    # Os dois slots do Foundry nao aparecem em `situacao()`: Claude precisa de
    # chave + recurso, e o endpoint OpenAI-compatible precisa de URL + chave.
    # Sem estes aliases, o backend funcionava mas o doctor continuava dizendo
    # que faltava credencial — exatamente o tipo de falso bloqueio que torna a
    # preparacao da PoC impossivel de confiar.
    foundry_claude = credenciais.situacao_do_foundry().configured
    foundry_openai = credenciais.situacao_do_compat().configured
    resultado.update(
        {
            "foundry": foundry_claude,
            "foundry-claude": foundry_claude,
            "compat": foundry_openai,
            "openai-compat": foundry_openai,
            "foundry-openai": foundry_openai,
        }
    )
    return resultado


# ── as checagens ────────────────────────────────────────────────────────────


def _digest_de(nome: str, no_ollama: dict[str, str]) -> str | None:
    """O digest do modelo, tolerando a tag implicita do Ollama.

    `ollama list` imprime `morada-base:latest`, e o `models.yaml` costuma trazer
    `morada-base` — o Ollama trata os dois como o mesmo modelo, e comparar a
    string crua diria "nao esta instalado" sobre um modelo que esta ali.

    Este defeito existiu neste arquivo por alguns minutos e foi encontrado
    RODANDO o `doctor` na bateria da Morada, nao pelos testes: as fixtures usavam
    nomes sem tag dos dois lados, entao a diferenca nunca aparecia. E o mesmo
    tipo de papel cortado que o modulo inteiro existe para evitar.
    """
    if nome in no_ollama:
        return no_ollama[nome]
    if ":" not in nome:
        return no_ollama.get(f"{nome}:latest")
    return None


def _checar_ollama(modelos: list, no_ollama: dict[str, str] | None) -> list[Checagem]:
    """Ollama de pe, e cada modelo do `models.yaml` registrado nele.

    Quando o Ollama esta fora, NAO adianta reclamar de modelo ausente: todos
    estariam ausentes, e a lista de cinco linhas identicas esconderia a unica
    que importa. Uma causa produz uma checagem.
    """
    if no_ollama is None:
        return [
            Checagem(
                codigo="ollama-parado",
                gravidade=IMPEDE,
                titulo="Ollama did not answer",
                acao="ollama serve",
                dados={},
                etapa="generate",
            )
        ]

    faltando = [m for m in modelos if _digest_de(m.ollama_name, no_ollama) is None]
    if not faltando:
        return []

    nomes = ", ".join(m.ollama_name for m in faltando)
    return [
        Checagem(
            codigo="modelo-nao-registrado",
            gravidade=IMPEDE,
            titulo=f"Not registered in Ollama: {nomes}",
            acao="Register the GGUF, or fix `ollama_name` in models.yaml",
            dados={"nomes": [m.ollama_name for m in faltando]},
            etapa="generate",
        )
    ]


def _checar_modelos_identicos(
    modelos: list,
    no_ollama: dict[str, str] | None,
    *,
    design: str = "comparison",
) -> list[Checagem]:
    """Os dois lados da comparacao sao o MESMO modelo.

    O aviso mais importante deste arquivo, porque e o unico que falha **sem
    sintoma**: o estudo roda inteiro, gasta horas de GPU e milhares de chamadas
    pagas, e produz um numero perfeitamente formatado que nao mede o que a pessoa
    queria medir. Nada quebra.

    **E `check_model_compatibility` nao pega — ele e o OPOSTO deste.** Aquele
    exige que arquitetura, quantizacao e chat template COINCIDAM, porque a R9 diz
    que os candidatos so podem diferir pelo treino. Dois modelos identicos passam
    por ele com nota maxima: coincidem em tudo. O buraco fica exatamente onde a
    regra e mais forte.

    Duas evidencias, e a ordem importa:

    1. **Digest do Ollama** — a prova forte. Mesmo digest e o mesmo peso, ainda
       que os nomes e os caminhos sejam diferentes.
    2. **`gguf_path` igual** — o atalho que funciona com o Ollama fora do ar, que
       e justamente quando a pessoa ainda esta montando o estudo.

    NAO e impedimento. Comparar um modelo com ele mesmo e um **controle de
    identidade** legitimo, e ate valioso. Com o mesmo peso, a mesma seed e
    geracao sequencial, ele deve produzir respostas identicas ou quase, muitos
    empates e nenhum vencedor sistematico. Se o juiz inventar preferencia ou
    mudar com a posicao, o instrumento falhou. Barrar isso proibiria o teste
    mais barato de credibilidade que existe.
    """
    if len(modelos) < 2:
        return [_controle_identidade_invalido()] if design == "identity_control" else []

    def _dup(pares: list[tuple[str, str]]) -> tuple[str, str] | None:
        vistos: dict[str, str] = {}
        for chave, valor in pares:
            if valor in vistos:
                return (vistos[valor], chave)
            vistos[valor] = chave
        return None

    if no_ollama:
        digests = [
            (m.key, d)
            for m in modelos
            if (d := _digest_de(m.ollama_name, no_ollama)) is not None
        ]
        achado = _dup(digests)
        if achado:
            return [
                _controle_identidade_confirmado(achado, "same digest in Ollama", "digest")
                if design == "identity_control"
                else _aviso_identicos(achado, "same digest in Ollama", "digest")
            ]

    achado = _dup([(m.key, m.gguf_path) for m in modelos if m.gguf_path])
    if achado:
        return [
            _controle_identidade_confirmado(achado, "same GGUF file", "gguf")
            if design == "identity_control"
            else _aviso_identicos(achado, "same GGUF file", "gguf")
        ]

    return [_controle_identidade_invalido()] if design == "identity_control" else []


def _controle_identidade_confirmado(
    par: tuple[str, str], evidencia: str, prova: str
) -> Checagem:
    a, b = par
    return Checagem(
        codigo="controle-identidade-confirmado",
        gravidade=OK,
        titulo=f"Identity control confirmed: '{a}' and '{b}' are the same model ({evidencia})",
        acao=None,
        dados={"a": a, "b": b, "prova": prova},
    )


def _controle_identidade_invalido() -> Checagem:
    return Checagem(
        codigo="controle-identidade-invalido",
        gravidade=IMPEDE,
        titulo="Identity control declared, but the two seats do not resolve to the same weights",
        acao=(
            "Point both seats at the same GGUF and Ollama model, or change "
            "`design` to `comparison`."
        ),
        dados={},
        etapa="generate",
    )


def _aviso_identicos(par: tuple[str, str], evidencia: str, prova: str) -> Checagem:
    a, b = par
    return Checagem(
        codigo="modelos-identicos",
        gravidade=IMPEDE,
        titulo=f"'{a}' and '{b}' are the same model ({evidencia})",
        acao=(
            "This is an identity control, not a model comparison. With the same "
            "weights and seed, expect identical or near-identical answers, ties, "
            "and no systematic side preference. Point one seat at other weights "
            "before claiming an augmentation effect."
        ),
        dados={"a": a, "b": b, "prova": prova},
        etapa="generate",
    )


def _checar_jurados(perfil, credenciais: dict[str, bool]) -> list[Checagem]:
    """Cada assento do juri tem credencial.

    Trava `judge`, NAO `generate`. A distincao economiza o dia de quem esta
    comecando: gerar leva horas e nao precisa de chave nenhuma, entao o certo e
    disparar o `generate` agora e resolver a chave enquanto a GPU trabalha.
    """
    sem = sorted({j.backend for j in perfil.jurors if not credenciais.get(j.backend)})
    if not sem:
        return []

    total = len({j.backend for j in perfil.jurors})
    instrucoes: list[str] = []
    if "foundry-openai" in sem:
        instrucoes.append(
            "For foundry-openai, set JUDGE_BASE_URL, JUDGE_API_KEY and JUDGE_MODEL."
        )
    if "foundry-claude" in sem:
        instrucoes.append(
            "For foundry-claude, set ANTHROPIC_FOUNDRY_API_KEY, "
            "ANTHROPIC_FOUNDRY_RESOURCE (or ANTHROPIC_FOUNDRY_BASE_URL) and "
            "JUDGE_CLAUDE_MODEL."
        )
    if not instrucoes:
        instrucoes.append(
            "Set it in Settings > Judge, or export the environment variable."
        )
    return [
        Checagem(
            codigo="jurado-sem-credencial",
            gravidade=IMPEDE,
            titulo=f"No credential for {len(sem)} of {total} jurors: {', '.join(sem)}",
            acao=" ".join(instrucoes),
            dados={"faltando": sem, "total": total},
            etapa="judge",
        )
    ]


def _checar_portoes(tem_training_ids: bool, tem_preregistro: bool) -> list[Checagem]:
    """Os dois portoes que a pessoa descobre um por tentativa.

    Eles nao sao burocracia: um run que se declara limpo sem ter checado
    contaminacao e pior que run nenhum, e endpoint escolhido depois de ver o
    resultado nao e endpoint. O que este modulo muda e o MOMENTO — os dois
    aparecem juntos, aqui, em vez de um a cada ida ao terminal.
    """
    saida: list[Checagem] = []
    if not tem_training_ids:
        saida.append(
            Checagem(
                codigo="contaminacao-nao-checada",
                gravidade=DECIDA,
                titulo="Contamination will not be checked",
                acao=(
                    "--training-ids <file> for a publishable run, or "
                    "--allow-uncontaminated for an EXPLORATORY one"
                ),
                etapa="generate",
            )
        )
    if not tem_preregistro:
        saida.append(
            Checagem(
                codigo="preregistro-ausente",
                gravidade=DECIDA,
                titulo="Without pre-registration, analyze produces no report",
                acao=(
                    "--preregistration <file> for a publishable run, or "
                    "--exploratory for a cut that will NOT go into the paper"
                ),
                etapa="analyze",
            )
        )
    return saida
