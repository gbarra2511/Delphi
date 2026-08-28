"""Tipos de dominio da conversa. Sem Psycopg, sem FastAPI, sem caminho.

Estes tipos atravessam a fronteira dos dois backends, e e por isso que nenhum
deles carrega `datetime`: tempo aqui e string ISO-8601 UTC com `Z`, normalizada
por `store.tempo`. Ver a nota daquele modulo.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = ["Conversa", "RespostaGravada", "TurnoGravado"]


@dataclass(frozen=True)
class Conversa:
    id: str
    #: 'arena' | 'relay'. Decide qual tela lista a conversa.
    kind: str
    created_at: str
    updated_at: str
    #: `None` e uma AFIRMACAO: ninguem nomeou ainda. A tela mostra a primeira
    #: pergunta como titulo provisorio e nao persiste esse provisorio, senao
    #: renomear depois pareceria editar o que a pessoa escreveu.
    title: str | None = None
    #: Qual perfil de estudo estava carregado. Unico fio entre a conversa e o
    #: estudo — sem ele, promover a caso de bateria nao sabe contra que rubrica.
    profile: str | None = None
    archived_at: str | None = None
    #: Quantos turnos ela tem. Vem da CONSULTA, nao de contador guardado:
    #: contador desincroniza, e a lista mostraria "3 turnos" numa conversa de 4.
    turns: int = 0


@dataclass(frozen=True)
class RespostaGravada:
    #: 'local' | 'remote' na Relay; a chave do modelo ('a', 'b') na Arena.
    role: str
    text: str
    #: O modelo RESOLVIDO, nao o declarado. Mesma razao do manifesto: gravar o
    #: declarado deixa a conversa dizendo "nao sei quem respondeu".
    model: str | None = None
    timings: dict | None = None
    #: Geracao interrompida no meio E dado. O turno grava com `error`
    #: preenchido em vez de nao gravar.
    error: str | None = None
    tool_calls: list[dict] = field(default_factory=list)
    #: Os digests das imagens que esta resposta MOSTROU.
    #:
    #: Sem isto, imagem em ferramenta e decoracao. A pergunta que a plataforma
    #: tem de responder e "o modelo escolheu a ordem 3, e a ordem 3 era qual
    #: arquivo?". Guardar so a ordem faria trocar a foto de um imovel REESCREVER
    #: retroativamente o que toda conversa passada mostrou — e uma rodada que
    #: afirmou "o modelo apresentou a fachada" viraria inverificavel.
    #:
    #: Digest e nao caminho nem ordem: ele identifica os bytes para sempre, onde
    #: eles estiverem.
    assets: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TurnoGravado:
    #: 1-based, e por conversa. Existe alem do id porque a ordem DENTRO da
    #: conversa e dado, e depender de sequencia global amarraria a ordem de uma
    #: conversa a quantos turnos as outras tiveram.
    ordinal: int
    created_at: str
    question: str
    #: A nota de suficiencia mora aqui. E ela que torna o limiar retroativo
    #: possivel: mover o corte vira `nota < limiar`, sem chamada e sem custo.
    route: dict | None = None
    #: Qual resposta foi ENTREGUE — a que entra no historico do turno seguinte.
    delivered_by: str | None = None
    seed: int | None = None
    answers: list[RespostaGravada] = field(default_factory=list)
