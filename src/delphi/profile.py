"""Perfil: um estudo comparativo descrito por completo, sem código.

É o que faz o núcleo ser reutilizável de verdade (spec §3). Rubrica, critérios,
casos, jurados e parâmetros de geração vivem aqui; o framework só lê. Estudo
novo é diretório novo, não `if` novo.

O perfil também é o que entra no manifesto como `profile_sha256`, então editar
um critério e re-rodar produz um run distinguível do anterior — em vez de dois
runs que se dizem iguais e não são.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import json

import yaml

from delphi.routing.cost import PriceTable
from delphi.rubric import DEFAULT_RUBRIC, Rubric, load_rubric

PROFILE_FILE = "profile.yaml"
RUBRIC_FILE = "rubrica.yaml"
SUFFICIENCY_RUBRIC_FILE = "rubrica-suficiencia.yaml"
BATTERY_FILE = "bateria.json"
TOOLS_FILE = "ferramentas.json"

#: Nomes de arquivo que um perfil pode trazer. Serve à mensagem de erro.
EXPECTED = (PROFILE_FILE, RUBRIC_FILE, BATTERY_FILE)


class ProfileError(RuntimeError):
    """Perfil ausente ou malformado, com o caminho esperado na mensagem."""


@dataclass(frozen=True)
class Juror:
    """Um assento do júri.

    `backend` e `model` saem do perfil; a CREDENCIAL sai do ambiente e nunca
    do arquivo — é o que permite versionar o perfil sem versionar segredo.
    """

    key: str
    backend: str = "anthropic"
    model: str | None = None
    #: Familia declarada quando o transporte nao a identifica sozinho, como um
    #: endpoint OpenAI-compatible do Foundry. Nunca e inferida do nome do modelo.
    family: str | None = None

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "backend": self.backend,
            "model": self.model,
            "family": self.family,
        }


@dataclass(frozen=True)
class RemoteTarget:
    """O destino remoto do roteamento.

    Modelo e provedor sao configuracao; a CREDENCIAL sai do ambiente. E o preco
    e DADO do estudo, nao do codigo — por isso vem do perfil, com fonte e data,
    e nao de uma constante que envelheceria em silencio.
    """

    key: str
    #: PREFERENCIA de provedor, nao exigencia. `None` deixa a maquina decidir.
    #:
    #: Era exigencia, e isso tornava o perfil de referencia inutilizavel para quem
    #: nao tem exatamente a credencial de quem o escreveu — numa ferramenta local
    #: e open source, isso e a maioria das pessoas. `resolver_remoto` atende a
    #: preferencia quando da e cai no que existe quando nao, dizendo qual foi.
    backend: str | None
    model: str
    #: `None` quando o perfil declara destino sem AFIRMAR custo.
    #:
    #: Ter destino remoto e saber quanto ele custa sao dois fatos. Exigir os dois
    #: juntos obrigava quem nao vai reportar economia a omitir `remote` — e ai a
    #: tela avisa "nenhum destino remoto disponivel" sobre uma configuracao
    #: correta. A regra de procedencia continua valendo para quem afirma: preco
    #: AUSENTE e permitido, preco INCOMPLETO nao.
    price: PriceTable | None

    def to_dict(self) -> dict:
        dados = {
            "key": self.key,
            "backend": self.backend,
            "model": self.model,
        }
        # A chave SOME em vez de virar `null`: a tela distingue "sem afirmacao de
        # custo" de "custo zero", e emitir nulo faria a segunda leitura parecer
        # possivel.
        if self.price is not None:
            dados["price"] = self.price.to_dict()
        return dados


@dataclass(frozen=True)
class Profile:
    """Tudo que define um estudo."""

    name: str
    root: Path
    rubric: Rubric
    #: `comparison` compara tratamentos; `identity_control` exige o mesmo peso
    #: nos dois assentos e testa se o instrumento inventa uma preferencia.
    design: str = "comparison"
    #: Rubrica do julgamento pontual de suficiencia, usada pelo roteamento.
    #: `None` quando o estudo nao faz roteamento — arquivo separado justamente
    #: para que editar uma nao invalide o cache da outra.
    sufficiency_rubric: Rubric | None = None
    #: Destino remoto. `None` quando o estudo nao faz roteamento.
    remote: RemoteTarget | None = None
    #: Ferramentas do estudo, como DICIONARIOS crus.
    #:
    #: Cru e nao `ToolDefinition` de proposito: aquele tipo vive em `delphi_app`, e
    #: `delphi` nao pode importar a aplicacao — e a fronteira que torna o nucleo
    #: reutilizavel. O perfil declara dado; quem materializa e o app.
    tools: list[dict] = field(default_factory=list)
    jurors: list[Juror] = field(default_factory=list)
    #: Parâmetros de geração. Os defaults valem para os dois modelos, sempre —
    #: a paridade da §6 da spec v1 continua sendo a garantia central.
    generation: dict = field(default_factory=dict)
    #: Chaves dos modelos comparados, na ordem dos assentos `a` e `b`.
    model_keys: list[str] = field(default_factory=lambda: ["a", "b"])
    n_samples: int = 3
    base_seed: int = 20260817
    swap: bool = True
    #: Limiar de quase-duplicata para a checagem de contaminação (§9.2).
    duplicate_threshold: float = 0.8
    gold_fraction: float = 0.25

    @property
    def battery_path(self) -> Path:
        return self.root / BATTERY_FILE

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "design": self.design,
            "rubric": self.rubric.to_dict(),
            "sufficiency_rubric": (
                self.sufficiency_rubric.to_dict() if self.sufficiency_rubric else None
            ),
            "remote": self.remote.to_dict() if self.remote else None,
            "tools": list(self.tools),
            "jurors": [j.to_dict() for j in self.jurors],
            "generation": self.generation,
            "model_keys": list(self.model_keys),
            "n_samples": self.n_samples,
            "base_seed": self.base_seed,
            "swap": self.swap,
            "duplicate_threshold": self.duplicate_threshold,
            "gold_fraction": self.gold_fraction,
        }


def load_profile(root: Path) -> Profile:
    """Carrega um perfil de um diretório.

    Sem `profile.yaml` o perfil não existe — e a mensagem diz o que ele deveria
    conter, porque o modo de falha mais provável aqui é alguém copiar o
    diretório de exemplo e esquecer de renomear o arquivo.
    """
    raiz = Path(root)
    caminho = raiz / PROFILE_FILE
    if not caminho.exists():
        raise ProfileError(
            f"Profile not found: {caminho}\n"
            f"A profile is a directory containing {', '.join(EXPECTED)}. "
            "Copy profiles/exemplo/ as a starting point."
        )

    bruto = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}

    design = str(bruto.get("design", "comparison"))
    if design not in {"comparison", "identity_control"}:
        raise ProfileError(
            "`design` must be `comparison` or `identity_control`, "
            f"got {design!r}."
        )

    caminho_rubrica = raiz / RUBRIC_FILE
    rubrica = load_rubric(caminho_rubrica) if caminho_rubrica.exists() else DEFAULT_RUBRIC

    caminho_suficiencia = raiz / SUFFICIENCY_RUBRIC_FILE
    suficiencia = load_rubric(caminho_suficiencia) if caminho_suficiencia.exists() else None

    remoto = _parse_remote(bruto.get("remote"))
    ferramentas = _parse_tools(raiz / TOOLS_FILE)

    jurados = [
        Juror(
            key=j["key"],
            backend=j.get("backend", "anthropic"),
            model=j.get("model"),
            family=j.get("family"),
        )
        for j in (bruto.get("jurors") or [])
    ]
    _validate_jurors(jurados)

    gold_fraction = float(bruto.get("gold_fraction", 0.25))
    if not 0.0 < gold_fraction <= 1.0:
        raise ProfileError(
            f"`gold_fraction` must be in (0, 1], got {gold_fraction}."
        )

    return Profile(
        name=bruto.get("name") or raiz.name,
        root=raiz,
        rubric=rubrica,
        design=design,
        sufficiency_rubric=suficiencia,
        remote=remoto,
        tools=ferramentas,
        jurors=jurados,
        generation=bruto.get("generation") or {},
        model_keys=list(bruto.get("model_keys") or ["a", "b"]),
        n_samples=int(bruto.get("n_samples", 3)),
        base_seed=int(bruto.get("base_seed", 20260817)),
        swap=bool(bruto.get("swap", True)),
        duplicate_threshold=float(bruto.get("duplicate_threshold", 0.8)),
        gold_fraction=gold_fraction,
    )


def _parse_tools(caminho: Path) -> list[dict]:
    """Le as ferramentas do perfil. Ausente devolve lista vazia.

    Valida a FORMA aqui — nome, schema, unicidade —, mas nao o `mock_handler`:
    conferir se ele existe exigiria importar os handlers, que vivem na
    aplicacao. Essa checagem fica no app, no momento de montar o registro.
    """
    if not caminho.exists():
        return []
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProfileError(f"{caminho} is not valid JSON: {exc}") from exc

    if not isinstance(bruto, list):
        raise ProfileError(f"{caminho} must be a LIST of tools.")

    nomes: list[str] = []
    for i, item in enumerate(bruto):
        if not isinstance(item, dict) or not item.get("name"):
            raise ProfileError(f"{caminho}: tool {i} has no `name`.")
        if not isinstance(item.get("parameters"), dict):
            raise ProfileError(
                f"{caminho}: tool '{item['name']}' has no `parameters` — the "
                "schema is what the model reads to know how to call it."
            )
        nomes.append(item["name"])

    repetidos = {n for n in nomes if nomes.count(n) > 1}
    if repetidos:
        raise ProfileError(
            f"{caminho}: nomes de ferramenta repetidos, o registro perderia um "
            f"deles em silencio: {', '.join(sorted(repetidos))}"
        )
    return bruto


def _parse_remote(bruto) -> RemoteTarget | None:
    """Le o destino remoto do perfil.

    Recusa preco sem procedencia em vez de aceitar um numero solto: custo
    reportado sem fonte e data nao e verificavel em seis meses, e o roteamento
    inteiro se justifica por custo.
    """
    if not bruto:
        return None

    preco = bruto.get("price") or {}
    if not preco:
        # Sem bloco de preco: o perfil declara o destino e NAO afirma custo. A
        # tela deixa de reportar economia, que e o comportamento honesto — o
        # contrario seria exigir um numero so para poder rotear.
        return RemoteTarget(
            key=bruto.get("key", "remoto"),
            backend=bruto.get("backend") or None,
            model=bruto.get("model", ""),
            price=None,
        )

    faltando = [c for c in ("input_per_mtok", "output_per_mtok", "source", "retrieved_at")
                if not preco.get(c)]
    if faltando:
        raise ProfileError(
            "The remote target needs `price` with "
            + ", ".join(("input_per_mtok", "output_per_mtok", "source", "retrieved_at"))
            + f". Missing: {', '.join(faltando)}.\n"
            "Prices change; without a source and a date the reported cost is not "
            "verifiable. Omit `price` entirely to declare the destination "
            "without claiming a cost."
        )
    try:
        tabela = PriceTable(
            model=bruto.get("model", "?"),
            input_per_mtok=float(preco["input_per_mtok"]),
            output_per_mtok=float(preco["output_per_mtok"]),
            currency=preco.get("currency", "USD"),
            source=str(preco["source"]),
            retrieved_at=str(preco["retrieved_at"]),
        )
    except (ValueError, TypeError) as exc:
        raise ProfileError(f"Tabela de preco invalida: {exc}") from exc

    return RemoteTarget(
        key=bruto.get("key", "remoto"),
        # SEM padrao: `anthropic` cravado aqui fazia todo perfil que omite o
        # campo declarar uma preferencia que o autor nunca escreveu — e ela seria
        # atendida ou substituida como se fosse escolha dele.
        #
        # `None` diz o que e verdade: o perfil nao opinou, a maquina decide.
        backend=bruto.get("backend") or None,
        model=bruto.get("model", ""),
        price=tabela,
    )


def _validate_jurors(jurados: list[Juror]) -> None:
    """Chave repetida quebraria o roteamento das respostas por jurado.

    Um único assento é uma avaliação individual válida. Nesse caso o CLI usa o
    próprio `PairwiseProtocol`, sem embrulhá-lo num `JuryProtocol`: há veredito,
    mas não há acordo entre jurados nem alegação de painel.

    Não validamos a REGRA de composição da §6.2 aqui — família diferente dos
    candidatos e diferente entre si. A razão registrada era que isso exigiria um
    mapa de modelo para família, que envelheceria em semanas; ela ficou pela
    metade desde que `delphi.familias` passou a existir. Lá a família é
    DECLARADA por quem sabe — a tabela de provedores para o remoto, o Ollama para
    o local — e é isso que a sala do júri ao vivo já aplica.
    O que falta aqui é ligar as duas coisas, e é trabalho de outro dia: o perfil
    declara jurados por `backend`, e traduzir isso para assento exige decidir o
    que fazer quando o backend é um agregador.
    """
    chaves = [j.key for j in jurados]
    repetidas = {k for k in chaves if chaves.count(k) > 1}
    if repetidas:
        raise ProfileError(
            "Chaves de jurado repetidas quebram o roteamento das respostas: "
            + ", ".join(sorted(repetidas))
        )
