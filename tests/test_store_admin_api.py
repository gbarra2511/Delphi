"""As rotas de armazenamento — a superficie do operador, num app isolado.

O app aqui monta SO o router de armazenamento. E o que prova que ele nao depende
de nada de `api.py`: nem de configuracao de modelo, nem de runtime do Ollama,
nem de `tools.json`. Quem for consertar a tela de Armazenamento nao pode
precisar de um Ollama de pe.

**Nenhum teste daqui exige Postgres**, e isso nao e limitacao: as propriedades
que este arquivo protege — a senha nunca sair, a configuracao ruim ser recusada
sem derrubar o que servia, o aviso do `SUP-006` sair antes da troca — sao todas
observaveis do lado de ca da conexao. O caminho feliz de `ready` e do
`test_store_postgres.py`, que faz skip sem `DELPHI_TEST_DATABASE_URL`.

A senha usada em toda parte e `sup3rs3cr3t`, literal e improvavel: um teste que
procura "senha" acharia a palavra em qualquer lugar e passaria por acidente.
"""

from __future__ import annotations

import json
import os
import stat

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delphi_app import credenciais
from delphi_app.store import api as store_api
from delphi_app.store.api import CHAVE_NO_ARQUIVO, VARIAVEL, create_store_router
from delphi_app.store.runtime import StoreRuntime
from delphi_app.store.settings import StoreSettings

SENHA = "sup3rs3cr3t"

#: 127.0.0.1:1 recusa na hora — nenhum teste espera timeout de rede. A porta 1 e
#: privilegiada e nunca tem nada escutando.
URL_MORTA = f"postgresql://delphi:{SENHA}@127.0.0.1:1/delphi"


def _app(runtime, on_changed=None) -> TestClient:
    app = FastAPI()
    app.include_router(create_store_router(runtime, on_changed=on_changed))
    return TestClient(app)


@pytest.fixture
def isolado(tmp_path, monkeypatch):
    """Arquivo de credencial e ambiente presos ao `tmp_path`.

    Sem isto, um teste que salva a URL escreveria no `~/.delphi/credentials.json`
    de quem roda a suite — e a rota de persistencia so pode ser testada se
    persistir de verdade em algum lugar.
    """
    monkeypatch.setattr(credenciais, "ARQUIVO", tmp_path / "credentials.json")
    monkeypatch.setenv("DELPHI_CONVERSATIONS_DIR", str(tmp_path / "conv"))
    monkeypatch.setenv("DELPHI_ASSETS_DIR", str(tmp_path / "assets"))
    # Meio segundo: o unico caminho que conecta de verdade aqui e o que FALHA, e
    # a falha nao precisa de cinco segundos para ser falha.
    monkeypatch.setenv("DELPHI_DATABASE_CONNECT_TIMEOUT_SECONDS", "0.5")

    # A variavel e salva e restaurada A MAO, e nao por `monkeypatch`: o codigo
    # sob teste escreve em `os.environ` por conta propria, e o `monkeypatch` so
    # desfaz o que ele mesmo fez. Sem isto, uma URL gravada por um teste
    # atravessaria para o proximo.
    antes = os.environ.pop(VARIAVEL, None)
    # `SOMBRA` e estado mutavel de MODULO. Sem resetar, um teste que produz
    # sombra deixa o proximo vendo `shadowing=True` sem motivo — e a suite passa
    # a depender da ordem.
    store_api.SOMBRA["ativa"] = False
    try:
        yield tmp_path
    finally:
        if antes is None:
            os.environ.pop(VARIAVEL, None)
        else:
            os.environ[VARIAVEL] = antes


@pytest.fixture
async def disco(isolado):
    """Runtime em modo disco, ja iniciado. O modo de quem acabou de clonar."""
    runtime = StoreRuntime(StoreSettings.from_env(dict(os.environ)))
    await runtime.start()
    return runtime


@pytest.fixture
def cliente(disco):
    return _app(disco)


def _com_url(tmp_path, url: str) -> StoreRuntime:
    """Um runtime com URL configurada e NAO iniciado.

    Nao iniciar e o que deixa este arquivo testar a superficie sem Postgres: as
    settings carregam a URL — que e o que `GET` mascara e `DELETE` esquece —
    sem que ninguem tente abrir conexao.
    """
    return StoreRuntime(
        StoreSettings(
            url=url,
            conversations_dir=tmp_path / "conv",
            connect_timeout_seconds=0.5,
        )
    )


# ── o modo disco se descreve ────────────────────────────────────────────────


def test_o_modo_disco_e_reportado_como_modo_e_nao_como_falta(cliente):
    """`filesystem` com `url: null` — e nenhum campo de erro.

    Sem isto, a tela poderia passar a desenhar o modo disco como degradacao e
    empurrar para configurar Postgres quem so quer conversar com os modelos, que
    e a promessa do README.
    """
    corpo = cliente.get("/api/store").json()
    assert corpo["state"] == "filesystem"
    assert corpo["url"] is None
    assert corpo["reason"] is None
    assert corpo["source"] is None


def test_a_tela_recebe_o_comando_do_compose_e_nunca_a_execucao_dele(cliente):
    """`SUP-005`: o servidor entrega o texto; quem roda e a pessoa.

    Se algum dia alguem trocar isto por uma rota que executa, este teste
    continua passando — mas o campo existir e o que registra a decisao de que a
    execucao mora no terminal do operador.
    """
    corpo = cliente.get("/api/store").json()
    assert corpo["compose_command"] == "docker compose up -d db"
    assert "5433" in corpo["example_url"], (
        "o exemplo tem de casar com o compose.yaml, que usa 5433 para nao "
        "colidir com um Postgres ja instalado"
    )


async def test_o_estado_conta_o_que_esta_em_disco_antes_de_conectar(cliente, disco):
    """`SUP-006`: o aviso e PREVIO, e por isso a contagem sai no `GET`.

    Sem a contagem aqui, a tela so poderia avisar depois de conectar — quando as
    conversas ja sairam de vista e o aviso virou relatorio de estrago.
    """
    store = disco.conversations()
    await store.criar("arena")
    await store.criar("relay")

    corpo = cliente.get("/api/store").json()
    assert corpo["on_disk_conversations"] == 2
    assert corpo["on_disk_at_least"] is False


# ── a senha entra e nunca sai (`SUP-004`) ───────────────────────────────────


def test_o_estado_mostra_a_url_MASCARADA_e_nunca_a_senha(isolado):
    """Mascarada, e nao ausente — a distincao e do §20.

    `/api/health` esconde ate o host; aqui o host aparece de proposito, porque
    esta e a tela de quem acabou de configurar e o erro mais comum de todos e
    ter apontado para o banco errado. Esconder o host esconderia a informacao de
    quem precisa dela; mascarar a senha resolve o risco.
    """
    cliente = _app(_com_url(isolado, f"postgresql://delphi:{SENHA}@db.local:5433/x"))

    corpo = cliente.get("/api/store").json()
    assert corpo["url"] == "postgresql://delphi:***@db.local:5433/x"
    assert SENHA not in json.dumps(corpo)


def test_NENHUMA_rota_devolve_a_senha_em_estado_nenhum(isolado):
    """A varredura, e ela cobre as quatro rotas de uma vez.

    O modelo Pydantic ja nao tem campo para a URL crua, mas `detail` de
    `HTTPException` e um dicionario livre — e o caminho de ERRO e justamente
    onde a senha viaja mais, porque a mensagem do Psycopg carrega a conninfo
    inteira. Este teste falha se qualquer resposta, de sucesso ou de falha,
    deixar a senha passar.
    """
    runtime = _com_url(isolado, URL_MORTA)
    os.environ[VARIAVEL] = URL_MORTA
    cliente = _app(runtime)

    respostas = [
        cliente.get("/api/store"),
        cliente.post("/api/store/connection", json={"url": URL_MORTA}),
        cliente.post("/api/store/migrate"),
        cliente.delete("/api/store/connection"),
    ]
    for resposta in respostas:
        assert SENHA not in resposta.text, (
            f"a senha vazou em {resposta.request.method} {resposta.request.url.path}"
        )


def test_a_recusa_de_url_invalida_nao_ecoa_a_url(cliente):
    """422, e a mensagem fala do ESQUEMA sem repetir o que foi enviado.

    Uma URL invalida ainda pode ter senha dentro (`DB-CONF-003`), e a mensagem
    de erro e o lugar de onde ela mais viaja: ela vai para log de proxy, para o
    console do navegador e para o print de quem abre o issue.
    """
    resposta = cliente.post(
        "/api/store/connection", json={"url": f"mysql://delphi:{SENHA}@h/x"}
    )
    assert resposta.status_code == 422
    assert SENHA not in resposta.text
    assert "postgresql://" in resposta.text


def test_o_esquema_postgres_curto_ganha_a_recusa_propria(cliente):
    """Heroku, Render e Supabase emitem `postgres://`.

    Uma recusa generica mandaria a pessoa procurar uma diferenca de duas letras
    num campo que ela colou do console do provedor.
    """
    resposta = cliente.post(
        "/api/store/connection", json={"url": "postgres://delphi@h:5433/x"}
    )
    assert resposta.status_code == 422
    assert "postgres://" in resposta.text and "postgresql://" in resposta.text


# ── conectar nao pode derrubar o que ja servia ──────────────────────────────


async def test_banco_que_nao_responde_devolve_o_estado_e_nao_500(cliente, disco):
    """400 com `state` e `reason`: e configuracao do usuario, nao bug do Delphi.

    500 mandaria abrir issue por uma senha errada. 503 afirmaria que o Delphi
    esta fora — e ele nao esta: continua servindo do disco, que e o que o teste
    seguinte verifica.
    """
    resposta = cliente.post("/api/store/connection", json={"url": URL_MORTA})

    assert resposta.status_code == 400
    detalhe = resposta.json()["detail"]
    assert detalhe["state"] == "unavailable"
    assert detalhe["reason"]
    assert "docker compose" in detalhe["hint"]


async def test_a_falha_ao_conectar_deixa_o_modo_disco_INTACTO(cliente, disco):
    """O runtime que estava servindo nao pode ser derrubado pela tentativa.

    Sem isto, uma senha digitada errada trocaria uma configuracao errada por uma
    plataforma parada: as conversas em disco sumiriam da tela e o operador nao
    teria como voltar sem reiniciar o servidor.
    """
    await disco.conversations().criar("arena")

    cliente.post("/api/store/connection", json={"url": URL_MORTA})

    corpo = cliente.get("/api/store").json()
    assert corpo["state"] == "filesystem"
    assert corpo["on_disk_conversations"] == 1
    assert disco.conversations() is not None


def test_url_em_branco_nao_desconecta_pela_rota_que_conecta(cliente):
    """`"   "` vira `None` em `from_env`, e `None` significa modo disco.

    Sem esta recusa, um campo vazio enviado por engano DESCONECTARIA o banco
    pela rota cujo unico proposito e conecta-lo — e a resposta seria `200`.
    """
    resposta = cliente.post("/api/store/connection", json={"url": "   "})
    assert resposta.status_code == 422
    assert "DELETE /api/store/connection" in resposta.text


# ── o aviso do `SUP-006`, sem precisar de um Postgres de pe ─────────────────


class _RuntimePronto(StoreRuntime):
    """Um `StoreRuntime` que chega a `ready` sem banco nenhum.

    Substitui SO o `start()`: o `__init__` e o real, entao o objeto tem os
    mesmos atributos que um runtime de producao e o transplante de `_adotar`
    move exatamente o mesmo conjunto. Um duble montado a mao poderia esquecer um
    atributo, e o teste passaria por um motivo que producao nao tem.

    Existe porque o aviso do `SUP-006` so aparece no caminho FELIZ, e sem isto a
    unica garantia dele estaria num teste que faz skip na maquina de quem nao
    subiu o Docker — ou seja, quase sempre.
    """

    async def start(self):
        from delphi_app.store.status import StoreStatus

        self._status = StoreStatus(state="ready", current_version=1, latest_version=1)
        return self._status


async def test_conectar_avisa_quantas_conversas_saem_de_vista(
    cliente, disco, monkeypatch
):
    """`SUP-006`: trocar de backend em silencio seria split-brain pela interface.

    As conversas em disco NAO migram sozinhas. Ligar o banco com 3 gravadas
    deixa as 3 invisiveis — elas continuam la, intactas, mas a tela passa a ler
    do Postgres. Enquanto nao existir importacao, o aviso e a contencao honesta;
    sem ele, a pessoa conclui que perdeu o historico.
    """
    for _ in range(3):
        await disco.conversations().criar("arena")
    monkeypatch.setattr(store_api, "StoreRuntime", _RuntimePronto)

    corpo = cliente.post("/api/store/connection", json={"url": URL_MORTA}).json()

    assert corpo["hidden_conversations"] == 3
    assert "3 conversation(s)" in corpo["warning"]
    assert "no longer visible" in corpo["warning"]


async def test_conectar_sem_nada_em_disco_nao_inventa_aviso(cliente, monkeypatch):
    """Aviso sobre nada ensina a ignorar aviso — a licao do `shadowing`."""
    monkeypatch.setattr(store_api, "StoreRuntime", _RuntimePronto)

    corpo = cliente.post("/api/store/connection", json={"url": URL_MORTA}).json()

    assert corpo["hidden_conversations"] == 0
    assert corpo["warning"] is None


async def test_conectar_troca_o_backend_de_quem_ja_estava_servindo(
    cliente, disco, monkeypatch
):
    """O sucesso tambem transplanta: um objeto so, nunca dois.

    E a metade positiva de `test_a_troca_muda_O_OBJETO_e_nao_a_referencia`: sem
    isto, `_adotar` poderia estar sendo chamado so no caminho de desconectar.
    """
    monkeypatch.setattr(store_api, "StoreRuntime", _RuntimePronto)

    corpo = cliente.post("/api/store/connection", json={"url": URL_MORTA}).json()

    assert corpo["state"] == "ready"
    assert corpo["url"] == "postgresql://delphi:***@127.0.0.1:1/delphi"
    assert disco.status.state == "ready"
    assert disco.settings.url == URL_MORTA
    # A URL vale AGORA no processo e fica guardada para o proximo boot.
    assert os.environ[VARIAVEL] == URL_MORTA
    assert credenciais._ler_arquivo()[CHAVE_NO_ARQUIVO] == URL_MORTA


async def test_nao_persistir_no_conectar_nao_deixa_rastro_em_disco(
    cliente, monkeypatch
):
    """`persist=False` vale so para esta sessao do servidor."""
    monkeypatch.setattr(store_api, "StoreRuntime", _RuntimePronto)

    cliente.post(
        "/api/store/connection", json={"url": URL_MORTA, "persist": False}
    )

    assert os.environ[VARIAVEL] == URL_MORTA
    assert credenciais._ler_arquivo() == {}


# ── desconectar, e a troca que atinge quem segura a referencia ──────────────


def test_desconectar_volta_ao_modo_disco_e_esquece_a_url(isolado):
    """A URL sai do processo e do arquivo, e o estado volta a `filesystem`."""
    runtime = _com_url(isolado, URL_MORTA)
    os.environ[VARIAVEL] = URL_MORTA
    credenciais._escrever_arquivo({CHAVE_NO_ARQUIVO: URL_MORTA})

    corpo = _app(runtime).delete("/api/store/connection").json()

    assert corpo["state"] == "filesystem"
    assert corpo["url"] is None
    assert VARIAVEL not in os.environ
    assert CHAVE_NO_ARQUIVO not in credenciais._ler_arquivo()


def test_a_troca_muda_O_OBJETO_e_nao_a_referencia(isolado):
    """A propriedade de projeto do modulo, e a que evita duas verdades.

    `create_conversations_router` e `create_assets_router` capturam o
    `StoreRuntime` em CLOSURE, no boot. Se trocar de modo criasse um objeto novo
    e o publicasse em `app.state`, essas rotas continuariam lendo o objeto
    antigo: a tela de Armazenamento diria uma coisa e a de Conversas outra —
    split-brain causado pela interface, que e o que o `SUP-006` existe para
    evitar.

    O teste imita a closure de proposito: guarda a referencia ANTES e verifica
    que ela ve a troca.
    """
    runtime = _com_url(isolado, URL_MORTA)
    os.environ[VARIAVEL] = URL_MORTA
    quem_segura = runtime  # o que uma closure de outro router teria em maos

    _app(runtime).delete("/api/store/connection")

    assert quem_segura is runtime
    assert quem_segura.settings.url is None, (
        "o objeto injetado ficou com a configuracao velha — quem o capturou em "
        "closure continuaria servindo do backend antigo"
    )
    assert quem_segura.status.state == "filesystem"


# ── migrar ──────────────────────────────────────────────────────────────────


def test_migrar_sem_url_e_recusado_com_o_que_fazer(cliente):
    """409 e o caminho, e nao 500 nem um traceback de SQL.

    Sem banco nao ha schema, entao nao ha o que migrar. A recusa precisa dizer
    qual e o passo anterior — senao a tela oferece um botao que so sabe falhar.
    """
    resposta = cliente.post("/api/store/migrate")

    assert resposta.status_code == 409
    detalhe = resposta.json()["detail"]
    assert "POST /api/store/connection" in detalhe["hint"]


def test_migrar_com_banco_fora_nao_publica_a_falha_por_cima_do_que_servia(isolado):
    """A tentativa de migrar nao pode degradar o estado publicado.

    O estado de quem estava servindo fica como estava e a razao fresca vai na
    resposta — que e onde quem clicou esta olhando. O contrario faria um clique
    em "migrar" derrubar a tela de Conversas.
    """
    runtime = _com_url(isolado, URL_MORTA)
    antes = runtime.status.state

    resposta = _app(runtime).post("/api/store/migrate")

    assert resposta.status_code == 409
    assert resposta.json()["detail"]["reason"]
    assert runtime.status.state == antes


# ── persistencia: o mesmo arquivo, a mesma permissao ────────────────────────


def test_a_url_salva_vai_para_o_arquivo_a_0600(isolado):
    """0600, fora do repositorio. E a senha do banco.

    Um `git add -A` distraido dentro do repositorio publica a senha, e nao ha
    como despublicar; um arquivo legivel por outro usuario da o mesmo resultado
    numa maquina compartilhada.
    """
    store_api._guardar_url(URL_MORTA, persistir=True)

    assert os.environ[VARIAVEL] == URL_MORTA
    assert credenciais._ler_arquivo()[CHAVE_NO_ARQUIVO] == URL_MORTA
    # POSIX exposes the private-file mode contract; Windows/NTFS does not
    # provide a portable equivalent for chmod(0600).  The durable credential
    # assertions above are the cross-platform security guarantee.
    if os.name == "posix":
        modo = stat.S_IMODE(credenciais.ARQUIVO.stat().st_mode)
        assert modo == 0o600, f"permissao {oct(modo)}"


def test_nao_persistir_vale_so_para_esta_sessao(isolado):
    """`persist=False` aplica agora e nao deixa rastro no disco.

    E o caso da URL de um banco de terceiro que nao deve ficar na maquina.
    """
    store_api._guardar_url(URL_MORTA, persistir=False)

    assert os.environ[VARIAVEL] == URL_MORTA
    assert credenciais._ler_arquivo() == {}


def test_o_que_a_pessoa_salvou_pela_tela_ganha_do_export_do_shell(isolado):
    """UMA regra de precedencia na plataforma, nao duas.

    `credenciais.py` inverteu isto para chave de API e diz, em comentario, "UMA
    regra de precedencia, nao duas". Duas regras contrarias seria o pior dos
    mundos: a pessoa salva na tela, a chave passa a valer e a URL do banco nao, e
    nada explica a diferenca.

    O motivo da inversao: quem configura pela tela espera que aquilo valha. Com o
    shell ganhando, um `export` esquecido semanas atras vence em silencio, e a
    tela mostra um valor que nao esta em uso.
    """
    credenciais._escrever_arquivo({CHAVE_NO_ARQUIVO: "postgresql://salva@h/x"})
    os.environ[VARIAVEL] = "postgresql://do-shell@h/x"

    assert store_api.carregar_url_do_disco() == "postgresql://salva@h/x"
    assert os.environ[VARIAVEL] == "postgresql://salva@h/x"


def test_o_export_perdido_e_REPORTADO(isolado):
    """Inverter a precedencia sem reportar trocaria um silencio por outro.

    A pessoa veria a URL salva funcionando e nao saberia que o `export` dela esta
    fora de uso — e passaria a tarde tentando entender por que mudar a variavel
    nao muda nada.
    """
    credenciais._escrever_arquivo({CHAVE_NO_ARQUIVO: "postgresql://salva@h/x"})
    os.environ[VARIAVEL] = "postgresql://do-shell@h/x"
    store_api.carregar_url_do_disco()

    assert store_api.SOMBRA["ativa"] is True
    corpo = _app(StoreRuntime(StoreSettings())).get("/api/store").json()
    assert corpo["shadowing"] is True


def test_o_mesmo_valor_nos_dois_lugares_NAO_e_sombra(isolado):
    """Sombra e sobre DIVERGENCIA, nao coincidencia.

    Quem salvou e depois exportou o mesmo valor nao precisa de aviso nenhum, e
    avisar ali treinaria a pessoa a ignorar o aviso.
    """
    credenciais._escrever_arquivo({CHAVE_NO_ARQUIVO: "postgresql://igual@h/x"})
    os.environ[VARIAVEL] = "postgresql://igual@h/x"
    store_api.carregar_url_do_disco()

    assert store_api.SOMBRA["ativa"] is False


def test_sem_export_a_url_salva_volta_a_valer(isolado):
    """Sem isto, "lembrar" seria um botao que nao lembra de nada."""
    credenciais._escrever_arquivo({CHAVE_NO_ARQUIVO: "postgresql://salva@h/x"})

    assert store_api.carregar_url_do_disco() == "postgresql://salva@h/x"
    assert os.environ[VARIAVEL] == "postgresql://salva@h/x"


def test_backend_change_notifies_consumers_after_runtime_adoption(disco):
    changes = []
    client = _app(disco, on_changed=lambda: changes.append(True))

    response = client.delete("/api/store/connection")

    assert response.status_code == 200
    assert changes == [True]
