"""A imagem chega a conversa, e a conversa prova quais BYTES ela mostrou.

A cadeia inteira em cinco elos: o catalogo diz que um ativo e a ordem N de um
imovel; `present_property` devolve o digest junto da midia; o turno grava esse
digest em `RespostaGravada.assets`; a bolha desenha; e nada disso pode mexer no
texto que o modelo le.

O ultimo elo e o que mais pesa aqui, e por isso ele e o primeiro arquivo:
`test_o_formato_de_fio_e_byte_a_byte_o_de_sempre` congela a linha do catalogo
caractere por caractere. Os modelos foram fine-tunados lendo aquela forma —
mudar uma virgula nao quebra nada, so faz a PoC medir a capacidade deles de ler
um formato novo em vez de medir o efeito do augmentation. E um defeito que passa
por toda revisao porque parece limpeza.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app.api import create_app
from delphi_app.config import AppConfig, GenerationParams, ModelSpec
from delphi_app.runtime.base import ToolCallEvent
from delphi_app.store.assets.api import create_assets_router
from delphi_app.store.assets.catalogo import CatalogoEmMemoria
from delphi_app.store.runtime import StoreRuntime
from delphi_app.store.settings import StoreSettings
from delphi_app.tools import mocks
from delphi_app.tools.midias import (
    aplicar_catalogo,
    digests_de_resultado,
    digests_mostrados,
)
from delphi_app.tools.registry import ToolDefinition, ToolRegistry
from tests.fakes import FakeRuntime
from tests.test_store_imagem import png

RAIZ = Path(__file__).resolve().parent.parent
FRONT = RAIZ / "frontend" / "src"

#: Comentario de bloco e de linha do TypeScript, para os testes que leem a FORMA
#: de um componente. Ver `_sem_comentario` de `test_frontend_architecture` — e a
#: mesma razao, e ela custou caro aqui: a primeira versao de
#: `test_a_bolha_trata_digest_SEM_bytes` era VACUA, porque o docstring do
#: componente cita `onError` por extenso ao explicar por que ele existe. Apaguei
#: o atributo de proposito e o teste passou verde, satisfeito pela explicacao.
_COMENTARIO = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


def _sem_comentario(caminho: str) -> str:
    return _COMENTARIO.sub("", (FRONT / caminho).read_text(encoding="utf-8"))

#: 32 KiB — o mesmo teto de `test_store_assets`, pela mesma razao: a fixture de
#: PNG gera IDAT de verdade e um 80x60 passa de 10 KB.
TETO = 32 * 1024

#: Um catalogo do formato do perfil, SEM digest nenhum. E o estado de hoje: o
#: `tools.json` descreve as midias e nenhuma tem ativo correspondente.
CATALOGO = {
    "imoveis": {
        "P1": {
            "nome": "Plano Teste",
            "midias": [
                {"ordem": 1, "tipo": "foto", "categoria": "Fachada",
                 "mime": "image/png", "arquivo": "f.png"},
                {"ordem": 2, "tipo": "planta", "categoria": "Planta Tipo",
                 "mime": "application/pdf", "arquivo": "p.pdf"},
            ],
        }
    }
}

SHA_A = "a" * 64
SHA_B = "b" * 64


def _com_digest(**por_ordem: str) -> dict:
    """`CATALOGO` com `asset_sha` em algumas ordens. Copia, nunca muta o modulo."""
    copia = json.loads(json.dumps(CATALOGO))
    for midia in copia["imoveis"]["P1"]["midias"]:
        digest = por_ordem.get(f"o{midia['ordem']}")
        if digest:
            midia["asset_sha"] = digest
    return copia


# ── o formato de fio ────────────────────────────────────────────────────────


def test_o_formato_de_fio_e_byte_a_byte_o_de_sempre():
    """A linha do catalogo, congelada caractere por caractere.

    Nao e teste de implementacao: e o contrato com um peso ja treinado. A
    migration `0002_assets.sql` escreve a regra — *"trocar a FONTE dos dados e
    permitido, trocar o formato mediria a capacidade deles de ler formato
    novo"* — e sem este teste a regra e um comentario.

    O modo de falha e o pior que existe: nada quebra. A ferramenta responde, o
    modelo responde, a rodada termina, e o numero que sai mede outra coisa.
    """
    assert mocks._MEDIA_LINE == "- T: {tipo}, O: {ordem}, C: {categoria};"


def test_o_catalogo_em_texto_sai_com_o_cabecalho_e_o_espaco_de_sempre():
    """O texto INTEIRO, e nao um `in`.

    Um `assert "- T: foto" in saida` passa com o cabecalho trocado, com o espaco
    depois de `(C):` removido e com uma linha em branco a mais. Os tres mudam o
    prompt. A igualdade e o unico jeito de o teste ver o que ele diz ver — repare
    no espaco antes do `\\n` da segunda linha: ele esta no dataset real.
    """
    assert mocks.catalogo_de_midias({"id": "P1"}, CATALOGO) == (
        "Nome do empreendimento: Plano Teste\n"
        "Midias disponiveis (Tipo (T), Ordem (O) e Categoria (C)): \n"
        "- T: foto, O: 1, C: Fachada;\n"
        "- T: planta, O: 2, C: Planta Tipo;"
    )


def test_catalogar_um_ativo_NAO_muda_um_byte_do_que_o_modelo_le():
    """A propriedade que torna a feature inteira segura de usar.

    `aplicar_catalogo` projeta o store sobre o `mock_data` das ferramentas, e
    escreve UM campo: `asset_sha`. Se ela pudesse tocar `tipo` ou `categoria`,
    um erro de digitacao na tela de Ativos — "Fachda" — passaria a alterar o
    prompt no meio de uma bateria, e a rodada mediria leitura de um catalogo que
    ninguem revisou.
    """
    registro = ToolRegistry.from_profile(
        [
            {"name": "discoverAvailableMedias", "parameters": {},
             "mock_handler": "catalogo_de_midias",
             "mock_data": json.loads(json.dumps(CATALOGO))},
            {"name": "present_property", "parameters": {},
             "mock_handler": "apresentar_imovel",
             "mock_data": json.loads(json.dumps(CATALOGO))},
        ]
    )
    antes = registro.execute("discoverAvailableMedias", {"id": "P1"})

    # O store afirma OUTRO tipo e OUTRA categoria para a mesma ordem.
    aplicar_catalogo(
        registro,
        CatalogoEmMemoria(
            {"P1": [{"ordem": 1, "tipo": "video", "categoria": "Outra coisa",
                     "asset_sha": SHA_A}]}
        ),
    )
    depois = registro.execute("discoverAvailableMedias", {"id": "P1"})

    assert depois == antes, "catalogar mexeu no texto que o modelo le"
    # E o digest CHEGOU, senao o teste acima seria satisfeito por nao fazer nada.
    assert registro.execute(
        "present_property", {"property_id": "P1", "orders": [1]}
    )["medias"][0]["sha256"] == SHA_A


# ── present_property devolve o digest ───────────────────────────────────────


def test_present_property_devolve_o_digest_da_midia():
    saida = mocks.apresentar_imovel(
        {"property_id": "P1", "orders": [1]}, _com_digest(o1=SHA_A)
    )
    assert saida["medias"][0]["sha256"] == SHA_A


def test_o_digest_e_ACRESCENTADO_e_os_campos_antigos_ficam():
    """`filename` e `type` fazem parte do que o modelo ja ve.

    Renomear ou remover um deles mediria a capacidade do modelo de ler um retorno
    novo — o mesmo argumento do formato de fio, um nivel acima.
    """
    saida = mocks.apresentar_imovel(
        {"property_id": "P1", "orders": [2]}, _com_digest(o2=SHA_B)
    )
    assert saida["medias"][0] == {
        "type": "application/pdf",
        "filename": "p.pdf",
        "categoria": "Planta Tipo",
        "sha256": SHA_B,
    }


def test_sem_ativo_correspondente_o_digest_sai_AUSENTE_e_a_ferramenta_responde():
    """O caso das sementes de hoje: catalogo sem digest nenhum.

    Ausente e nao `None`: `None` seria um terceiro valor com o mesmo significado,
    e o modelo leria uma chave que nao diz nada — enquanto a ausencia e
    exatamente o que o catalogo esta afirmando.
    """
    saida = mocks.apresentar_imovel({"property_id": "P1", "orders": [1, 2]}, CATALOGO)
    assert [m["filename"] for m in saida["medias"]] == ["f.png", "p.pdf"]
    assert all("sha256" not in m for m in saida["medias"])


def test_um_catalogo_vazio_nao_quebra_nenhuma_das_duas_ferramentas():
    """Store recem-criado, zero linhas em `property_media`.

    E o estado em que a plataforma esta antes de alguem catalogar qualquer coisa,
    e nele as ferramentas tem de continuar respondendo como sempre.
    """
    registro = ToolRegistry()
    assert aplicar_catalogo(registro, CatalogoEmMemoria()) == 0

    texto = registro.execute("discoverAvailableMedias", {"id": "PLANO-600"})
    assert texto.startswith("Nome do empreendimento:")

    escolha = registro.execute(
        "present_property", {"property_id": "PLANO-600", "orders": [1]}
    )
    assert escolha["medias"][0]["filename"] == "roteador-dual.png"
    assert "sha256" not in escolha["medias"][0]


def test_descatalogar_TIRA_o_digest_da_ferramenta():
    """`aplicar_catalogo` e projecao total, e nao acumulo.

    Sem o `pop`, o digest velho ficaria colado no `mock_data` do processo e a
    ferramenta continuaria devolvendo o sha de uma foto que ninguem mais afirma
    ser aquela ordem — a mentira mais cara possivel numa trilha de auditoria,
    porque ela e plausivel.
    """
    registro = ToolRegistry.from_profile(
        [{"name": "present_property", "parameters": {},
          "mock_handler": "apresentar_imovel", "mock_data": _com_digest(o1=SHA_A)}]
    )
    aplicar_catalogo(registro, CatalogoEmMemoria())
    saida = registro.execute("present_property", {"property_id": "P1", "orders": [1]})
    assert "sha256" not in saida["medias"][0]


def test_uma_ferramenta_sem_catalogo_nenhum_nao_e_tocada():
    """`aplicar_catalogo` varre TODAS as ferramentas do registro.

    Sem a guarda de forma, a primeira ferramenta de busca — cujo `mock_data` tem
    `itens` e nao `imoveis` — derrubaria o turno inteiro com `AttributeError`.
    """
    registro = ToolRegistry()
    antes = registro.execute("searchPlans", {"nome": "Ultra"})
    aplicar_catalogo(registro, CatalogoEmMemoria({"P1": [{"ordem": 1, "asset_sha": SHA_A}]}))
    assert registro.execute("searchPlans", {"nome": "Ultra"}) == antes


# ── do resultado da ferramenta para a resposta ──────────────────────────────


def test_os_digests_saem_do_RESULTADO_e_na_ordem_que_o_modelo_pediu():
    """Ordem preservada: `orders: [2, 1]` mostra a planta antes da fachada."""
    resultado = mocks.apresentar_imovel(
        {"property_id": "P1", "orders": [2, 1]}, _com_digest(o1=SHA_A, o2=SHA_B)
    )
    assert digests_de_resultado(resultado) == [SHA_B, SHA_A]


def test_o_mesmo_digest_duas_vezes_conta_uma():
    """`answer_asset` tem `PRIMARY KEY (answer_id, asset_sha)`.

    Mandar o repetido nao quebraria o Postgres — o `ON CONFLICT DO NOTHING`
    absorve —, mas a bolha desenharia a mesma foto duas vezes.
    """
    chamadas = [
        {"tool": "present_property", "result": {"medias": [{"sha256": SHA_A}]}},
        {"tool": "present_property", "result": {"medias": [{"sha256": SHA_A}]}},
    ]
    assert digests_mostrados(chamadas) == [SHA_A]


@pytest.mark.parametrize(
    "resultado",
    [
        None,
        "texto puro, como o catalogo devolve",
        {"error": "invalid_order", "message": "nao existe"},
        {"medias": "isto devia ser lista"},
        {"medias": [None, 7, {"filename": "sem digest"}, {"sha256": ""}]},
        {"medias": [{"sha256": 42}]},
    ],
)
def test_um_resultado_de_outra_forma_nao_derruba_o_turno(resultado):
    """Resultado de ferramenta e dado EXTERNO deste ponto de vista.

    Ele vem de `mock_result` escrito pela interface, de um handler de terceiro,
    ou de um erro. Levantar aqui derrubaria a gravacao de um turno cuja resposta
    ja esta na tela — perder a conversa para nao perder um campo acessorio.
    """
    assert digests_mostrados([{"tool": "x", "result": resultado}]) == []


def test_o_registro_do_relay_preenche_assets_sozinho():
    """Todo caminho de gravacao do roteador passa por `Registro.resposta`.

    Fosse um parametro, cada chamador teria de lembrar de preenche-lo — e quem
    esquecesse nao quebraria nada: a resposta grava, a conversa aparece, e as
    imagens somem so daquele caminho.
    """
    from delphi_app.relay import Registro

    registro = Registro(question="quero ver", seed=1)
    registro.resposta(
        "local",
        model="m",
        text="ok",
        tool_calls=[{"tool": "present_property", "result": {"medias": [{"sha256": SHA_A}]}}],
    )
    assert registro.answers[0]["assets"] == [SHA_A]


def test_uma_resposta_sem_ferramenta_grava_assets_vazio():
    from delphi_app.relay import Registro

    registro = Registro(question="oi", seed=1)
    registro.resposta("local", model="m", text="ola")
    assert registro.answers[0]["assets"] == []


# ── a rota de catalogo ──────────────────────────────────────────────────────


@pytest.fixture
async def acervo(tmp_path):
    """Um app com SO o router de ativos, em modo disco e ja iniciado."""
    runtime = StoreRuntime(
        StoreSettings.from_env(
            {
                "DELPHI_ASSETS_DIR": str(tmp_path / "assets"),
                "DELPHI_CONVERSATIONS_DIR": str(tmp_path / "conv"),
                "DELPHI_ASSET_MAX_BYTES": str(TETO),
            }
        )
    )
    await runtime.start()
    app = FastAPI()
    app.include_router(create_assets_router(runtime))
    yield TestClient(app)


def _subir(cliente, imagem: bytes = None) -> str:
    resposta = cliente.post("/api/assets?source=fachada.png", content=imagem or png(80, 60))
    assert resposta.status_code in (200, 201), resposta.text
    return resposta.json()["sha256"]


def test_catalogar_liga_o_ativo_a_ordem_de_um_imovel(acervo):
    sha = _subir(acervo)
    resposta = acervo.put(
        "/api/catalog/P1/3", json={"tipo": "foto", "categoria": "Fachada", "asset_sha": sha}
    )
    assert resposta.status_code == 200, resposta.text

    lido = acervo.get("/api/catalog/P1").json()["media"]
    assert lido == [{"ordem": 3, "tipo": "foto", "categoria": "Fachada", "asset_sha": sha}]


def test_catalogar_a_MESMA_ordem_de_novo_substitui_em_vez_de_acumular(acervo):
    """PUT, e nao POST: o par `(imovel, ordem)` E o recurso.

    Com POST, corrigir um erro de digitacao criaria uma segunda linha e a ordem 3
    passaria a ter duas fotos — e qual delas a ferramenta devolveria seria
    acidente da ordem de leitura.
    """
    primeiro = _subir(acervo)
    segundo = _subir(acervo, png(40, 30))
    corpo = {"tipo": "foto", "categoria": "Fachada", "asset_sha": primeiro}
    acervo.put("/api/catalog/P1/3", json=corpo)
    acervo.put("/api/catalog/P1/3", json={**corpo, "asset_sha": segundo})

    lido = acervo.get("/api/catalog/P1").json()["media"]
    assert [m["asset_sha"] for m in lido] == [segundo]


def test_catalogar_um_digest_que_nao_esta_no_acervo_e_recusado(acervo):
    """A checagem que troca "imagem faltando numa conversa daqui a tres semanas"
    por uma mensagem no momento do erro de digitacao."""
    resposta = acervo.put(
        "/api/catalog/P1/1", json={"tipo": "foto", "categoria": "F", "asset_sha": SHA_A}
    )
    assert resposta.status_code == 422
    assert "upload" in resposta.json()["detail"].lower()


def test_a_ordem_zero_e_recusada_na_BORDA(acervo):
    """`O: 0` e uma linha que os modelos nunca viram no fine-tuning.

    O `CHECK` do schema tambem impede, mas la o sintoma seria um erro de
    restricao do Postgres com o nome da constraint dentro.
    """
    sha = _subir(acervo)
    resposta = acervo.put(
        "/api/catalog/P1/0", json={"tipo": "foto", "categoria": "F", "asset_sha": sha}
    )
    assert resposta.status_code == 422


@pytest.mark.parametrize(
    "corpo",
    [
        {"tipo": "", "categoria": "F", "asset_sha": "x"},
        {"tipo": "foto", "categoria": "", "asset_sha": "x"},
        {"tipo": "foto", "categoria": "F", "asset_sha": "nao-e-um-digest"},
        {"tipo": "foto", "categoria": "F"},
    ],
)
def test_um_corpo_incompleto_nao_chega_ao_store(acervo, corpo):
    """`tipo` e `categoria` sao o `T` e o `C` da linha que o modelo le.

    Um default aqui inventaria metade do que ele vai ler.
    """
    if corpo.get("asset_sha") == "x":
        corpo = {**corpo, "asset_sha": _subir(acervo)}
    assert acervo.put("/api/catalog/P1/1", json=corpo).status_code == 422


def test_pedir_os_bytes_de_um_digest_que_nao_esta_no_acervo_e_404(acervo):
    """O estado "digest sem bytes" no nivel da rota.

    Ele e POSSIVEL de proposito: `answer_asset` guarda digest e nao chave
    estrangeira, porque uma trilha que quebrasse ao podar a tabela `asset` nao
    seria trilha. 404 e a resposta certa, e nunca 500 — que leria como defeito do
    servidor em vez de ativo ausente.
    """
    assert acervo.get(f"/api/assets/{SHA_A}/bytes").status_code == 404


# ── o turno grava o que a resposta MOSTROU ──────────────────────────────────


class RuntimeQueChamaFerramenta(FakeRuntime):
    """Chama a ferramenta na PRIMEIRA passada e escreve texto na segunda.

    `FakeRuntime` repete o roteiro a cada `chat_stream`, e o orquestrador fecha o
    laco agentico: com o roteiro fixo o modelo pediria a ferramenta tres vezes e
    o turno terminaria no teto de iteracoes. Isto reproduz o comportamento real —
    chamou, leu o retorno, respondeu.

    A alternancia e por PARIDADE das passadas e nao "so na primeira de todas":
    um teste de dois turnos precisa da ferramenta chamada nos DOIS, e com "so na
    primeira" o segundo turno responderia texto puro — o teste de catalogar no
    meio da sessao passaria a medir o silencio do fake em vez do catalogo.
    """

    async def chat_stream(self, spec, messages, params, tools):
        passadas = sum(1 for c in self.calls if c.model_key == spec.key)
        primeira = passadas % 2 == 0
        self.scripts = {
            spec.key: (
                [
                    ToolCallEvent(
                        model_key=spec.key,
                        tool_name="present_property",
                        arguments={"property_id": "PLANO-600", "orders": [1]},
                    )
                ]
                if primeira
                else ["Aqui esta a foto."]
            )
        }
        async for evento in super().chat_stream(spec, messages, params, tools):
            yield evento


@pytest.fixture
async def arena(tmp_path):
    """A aplicacao inteira, com armazenamento em disco e uma ferramenta de midia."""
    config = AppConfig(
        models=[ModelSpec(key="a", label="A", ollama_name="m-a", gguf_path="/tmp/a.gguf")],
        params=GenerationParams(),
    )
    store_runtime = StoreRuntime(
        StoreSettings.from_env(
            {
                "DELPHI_ASSETS_DIR": str(tmp_path / "assets"),
                "DELPHI_CONVERSATIONS_DIR": str(tmp_path / "conv"),
                "DELPHI_ASSET_MAX_BYTES": str(TETO),
            }
        )
    )
    app = create_app(
        config,
        RuntimeQueChamaFerramenta(),
        ToolRegistry(),
        Path("/tmp/nao_existe_cenario.json"),
        store_runtime=store_runtime,
    )
    with TestClient(app) as cliente:
        yield cliente


def _conversa_do_stream(corpo: str) -> str:
    for linha in corpo.strip().split("\n\n"):
        if linha.startswith("data: "):
            evento = json.loads(linha[6:])
            if evento.get("type") == "conversation":
                return evento["id"]
    raise AssertionError(f"o stream nao trouxe o id da conversa:\n{corpo}")


def test_um_turno_que_MOSTROU_uma_foto_grava_o_digest_dela(arena):
    """A cadeia inteira, de ponta a ponta, sem mock nenhum no meio.

    Sobe a imagem, cataloga como a ordem 1 do imovel, conversa, e le o turno de
    volta do store. O que se afirma e o elo que faltava: `RespostaGravada.assets`
    preenchido — os DOIS backends ja liam esse campo, e nada escrevia nele.
    """
    sha = _subir(arena)
    assert arena.put(
        "/api/catalog/PLANO-600/1",
        json={"tipo": "foto", "categoria": "Roteador dual-band", "asset_sha": sha},
    ).status_code == 200

    resposta = arena.post("/api/chat", json={"message": "mostra a foto", "targets": ["a"]})
    assert resposta.status_code == 200
    conversa = _conversa_do_stream(resposta.text)

    turnos = arena.get(f"/api/conversations/{conversa}/turns").json()["turns"]
    assert turnos[0]["answers"][0]["assets"] == [sha]


def test_o_digest_chega_ao_MODELO_junto_da_midia(arena):
    """O mesmo turno, olhado do outro lado: o retorno que o modelo leu.

    Sem esta afirmacao, o teste acima passaria com o digest sendo enxertado no
    turno por fora — e a conversa afirmaria uma imagem que a ferramenta nunca
    devolveu.
    """
    sha = _subir(arena)
    arena.put(
        "/api/catalog/PLANO-600/1",
        json={"tipo": "foto", "categoria": "Roteador dual-band", "asset_sha": sha},
    )
    corpo = arena.post("/api/chat", json={"message": "mostra", "targets": ["a"]}).text

    resultados = [
        json.loads(l[6:])
        for l in corpo.strip().split("\n\n")
        if l.startswith("data: ") and json.loads(l[6:]).get("type") == "tool_result"
    ]
    assert resultados, "a ferramenta nao foi chamada"
    assert resultados[0]["result"]["medias"][0]["sha256"] == sha
    # E o `filename` continua la, ao lado.
    assert resultados[0]["result"]["medias"][0]["filename"] == "roteador-dual.png"


def test_sem_catalogar_o_turno_grava_assets_vazio_e_nada_quebra(arena):
    """O estado de hoje. A ferramenta responde, o turno grava, e nao ha imagem."""
    resposta = arena.post("/api/chat", json={"message": "mostra", "targets": ["a"]})
    conversa = _conversa_do_stream(resposta.text)
    turno = arena.get(f"/api/conversations/{conversa}/turns").json()["turns"][0]
    assert turno["answers"][0]["assets"] == []
    assert turno["answers"][0]["tool_calls"], "a ferramenta continua sendo chamada"


def test_catalogar_no_meio_da_sessao_vale_no_turno_seguinte_sem_reiniciar(arena):
    """O catalogo e lido no inicio de CADA turno, e nao no boot.

    Aplicado so no boot, catalogar uma foto so faria efeito depois de reiniciar o
    servidor — e a pessoa que acabou de subir a imagem veria a ferramenta
    responder sem digest, sem nada dizendo por que.
    """
    primeiro = arena.post("/api/chat", json={"message": "antes", "targets": ["a"]})
    conversa = _conversa_do_stream(primeiro.text)

    sha = _subir(arena)
    arena.put(
        "/api/catalog/PLANO-600/1",
        json={"tipo": "foto", "categoria": "Roteador dual-band", "asset_sha": sha},
    )

    arena.post(
        "/api/chat",
        json={"message": "depois", "targets": ["a"], "conversation_id": conversa},
    )
    turnos = arena.get(f"/api/conversations/{conversa}/turns").json()["turns"]
    assert [t["answers"][0]["assets"] for t in turnos] == [[], [sha]]


# ── a bolha ─────────────────────────────────────────────────────────────────


def test_a_bolha_trata_digest_SEM_bytes_em_vez_de_mostrar_imagem_quebrada():
    """O unico gancho que o `<img>` oferece para um 404 e `onError`.

    Sem ele o navegador desenha o icone de imagem quebrada, que le como defeito
    da tela — quando o que houve foi o acervo ter sido trocado, que e um estado
    legitimo porque o vinculo e digest e nao chave estrangeira.

    Le a FORMA da correcao: nao ha runner de JS aqui, e e o bastante para a
    proxima limpeza que apagar o `onError` falhar em vez de passar.
    """
    fonte = _sem_comentario("shared/ui/MidiasDaResposta.tsx")
    assert "onError={" in fonte, "a miniatura perdeu o tratamento de bytes ausentes"

    # SO o corpo da miniatura. O componente de fora devolve `null` de forma
    # legitima — resposta sem imagem nenhuma nao desenha cabecalho —, e conferir
    # o arquivo inteiro deixaria passar a miniatura sumindo em silencio.
    corpo = fonte[fonte.index("function Miniatura(") : fonte.index("export function")]
    assert "t.midias.semBytes" in corpo, (
        "a frase de ativo ausente saiu do dicionario ou do estado de falha"
    )
    assert "return null" not in corpo, (
        "a miniatura passou a SUMIR quando os bytes faltam. Isso faz a conversa "
        "afirmar que a resposta nao mostrou nada — e ela mostrou; a ausencia dos "
        "bytes e informacao sobre o acervo, nao sobre o turno"
    )


def test_a_bolha_gravada_le_o_campo_ASSETS_e_nao_reconstroi_do_rastro():
    """Na tela de Conversas o turno ja esta no store.

    Derivar de novo a partir de `tool_calls` daria o mesmo valor hoje e passaria a
    divergir no dia em que um turno for importado sem rastro — e a versao GRAVADA
    e a auditavel.
    """
    fonte = _sem_comentario("features/conversations/ConversationsPage.tsx")
    assert "digests={resposta.assets}" in fonte
    assert "MidiasDaResposta" in fonte


@pytest.mark.parametrize(
    "arquivo",
    [
        "features/arena/components/Arena.tsx",
        "features/relay/RelayPage.tsx",
    ],
)
def test_a_conversa_ao_vivo_mostra_a_imagem_enquanto_a_resposta_chega(arquivo):
    """Durante o stream nao existe turno gravado, e a imagem tem de aparecer.

    Esperar a gravacao faria a foto surgir so depois de um F5 — o que e, para
    quem esta olhando, a mesma coisa que ela nao aparecer.
    """
    fonte = _sem_comentario(arquivo)
    assert "digestsDeResultados(" in fonte, (
        "a tela deixou de derivar os digests do resultado das ferramentas"
    )
    assert "<MidiasDaResposta" in fonte


def test_nenhuma_tela_monta_a_URL_dos_bytes_por_conta_propria():
    """`/api/assets/{sha}/bytes` tem UM dono: `shared/lib/ativos.ts`.

    Quatro telas mostram imagem de ativo e `features/` nao importa de
    `features/`. A saida facil e cada uma escrever a interpolacao — e a copia
    esquecida e a que continua pedindo a rota velha no dia em que ela mudar.
    """
    dono = "shared/lib/ativos.ts"
    intrusos = [
        str(p.relative_to(FRONT))
        for p in list(FRONT.rglob("*.ts")) + list(FRONT.rglob("*.tsx"))
        if str(p.relative_to(FRONT)) != dono
        and "/bytes" in _sem_comentario(str(p.relative_to(FRONT)))
    ]
    assert intrusos == [], f"segunda copia da URL dos bytes em: {intrusos}"


def test_o_bloco_midias_existe_nos_DOIS_idiomas():
    """Chave so em EN deixaria a legenda `undefined` no modo portugues.

    O `tsc` ja pega — `Dicionario` e `typeof EN` —, e este teste existe pela
    mensagem: ele diz QUAL bloco faltou.
    """
    fonte = (FRONT / "shared/i18n/dicionario.ts").read_text(encoding="utf-8")
    corte = fonte.index("const PT: Dicionario = {")
    assert "midias: {" in fonte[:corte], "falta o bloco `midias` em EN"
    assert "midias: {" in fonte[corte:], "falta o bloco `midias` em PT"


# ── o registro sobrevive ao disco ───────────────────────────────────────────


def test_o_digest_aplicado_sobrevive_a_serializacao_do_registro(tmp_path):
    """`ToolRegistry.save` grava `mock_data` inteiro, e `asset_sha` mora la.

    Nao e o caminho principal — o catalogo e reaplicado a cada turno —, mas um
    `tools.json` salvo depois de catalogar nao pode perder o vinculo em silencio
    e voltar sem imagem na proxima subida.
    """
    registro = ToolRegistry()
    aplicar_catalogo(
        registro,
        CatalogoEmMemoria(
            {"PLANO-600": [{"ordem": 1, "tipo": "foto", "categoria": "x", "asset_sha": SHA_A}]}
        ),
    )
    caminho = tmp_path / "tools.json"
    registro.save(caminho)

    relido = ToolRegistry.load(caminho)
    saida = relido.execute("present_property", {"property_id": "PLANO-600", "orders": [1]})
    assert saida["medias"][0]["sha256"] == SHA_A


def test_uma_ferramenta_sem_handler_continua_com_o_resultado_fixo():
    """Retrocompatibilidade: ferramenta criada pela interface nao tem `mock_data`."""
    registro = ToolRegistry()
    registro.upsert(
        ToolDefinition(name="fixa", description="d", parameters={}, mock_result={"ok": True})
    )
    aplicar_catalogo(registro, CatalogoEmMemoria({"P1": [{"ordem": 1, "asset_sha": SHA_A}]}))
    assert registro.execute("fixa", {}) == {"ok": True}


# ── o trace da Arena, e o defeito antigo que a midia revelou ────────────────


def test_o_trace_da_arena_aguenta_resultado_de_ferramenta_em_TEXTO():
    """`"error" in payload` levantava, e trocava a Arena por uma tela de erro.

    `ToolRegistry.execute` devolve `dict | str`, e `discoverAvailableMedias`
    devolve TEXTO de proposito — e assim que o dataset real responde, e os
    modelos foram fine-tunados lendo essa forma.

    `"error" in "Nome do empreendimento: ..."` levanta `TypeError` em
    JavaScript, e o `ErrorBoundary` do router substituia a tela inteira.

    O defeito e ANTIGO — estava no componente desde muito antes deste trabalho.
    Nunca tinha aparecido porque ninguem havia exercitado uma ferramenta de
    texto na Arena; so surgiu quando as fotos passaram a chegar na conversa e
    alguem finalmente pediu o catalogo.

    E o resumo do cabecalho tinha o irmao silencioso do mesmo erro:
    `Object.entries("Nome do...")` NAO levanta — devolve os caracteres
    indexados, e o trace mostrava `0: N  1: o  2: m` como se fosse um objeto de
    tres campos.
    """
    fonte = (
        Path(__file__).resolve().parent.parent
        / "frontend/src/features/arena/components/Arena.tsx"
    ).read_text(encoding="utf-8")

    assert 'in entry.payload' not in fonte, (
        "`in` sobre o payload cru volta a levantar com resultado de ferramenta "
        "em texto"
    )
    assert 'typeof payload === "string"' in fonte, (
        "`summarize` precisa tratar texto antes de `Object.entries`"
    )
    assert 'typeof payload !== "object"' in fonte or 'typeof payload === "object"' in fonte, (
        "o payload precisa ser estreitado para objeto antes de usar `in`"
    )
