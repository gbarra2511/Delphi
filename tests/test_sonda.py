"""A sonda de aptidao: este modelo serve para que?

O teste que carrega mais decisao e
`test_um_veredito_QUASE_valido_NAO_passa`. Ele e a razao de a sonda existir: um
modelo que quase produz o schema e pior que um que nao produz nada, porque o
parser recusa, o par vira abstencao, e o lote termina com uma taxa de vitoria
calculada sobre um terco dos pares — bem formatada, com intervalo estreito, e sem
nenhum aviso. Uma sonda leniente entregaria esse modelo com um selo verde.

O segundo e `test_sondar_modelo_LOCAL_nao_gasta_dinheiro`, junto com
`test_sondar_REMOTO_sem_autorizacao_nao_faz_requisicao_nenhuma`: os dois juntos
sao a guarda de custo, e ela e estrutural em vez de um aviso na tela. Aviso pode
ser ignorado por quem escreve a proxima tela; `raise` nao.
"""

from __future__ import annotations

import json

import pytest

from delphi.judge_schema import Judgment
from delphi_app.sonda import (
    JURADO,
    LOCAL,
    REMOTO,
    RESPONDE,
    TOOL_CALL,
    Alvo,
    SondaPaga,
    alvo_no_ollama,
    avaliar_resposta,
    avaliar_tool_call,
    avaliar_veredito,
    payload_do_jurado,
    sondar,
)

#: Um veredito que valida contra `Judgment`. Escrito a mao e nao gerado pelo
#: modelo Pydantic de proposito: se `Judgment` mudar de forma, este literal para
#: de validar e o teste falha — que e exatamente o aviso que se quer, porque um
#: jurado aprovado sob o schema antigo nao serve para o novo.
VEREDITO_BOM = json.dumps(
    {
        "scores": [
            {"criterion": "clareza", "a": 2, "b": 1},
            {"criterion": "acao", "a": 2, "b": 0},
        ],
        "winner": "a",
        "rationale": "A primeira da precos e oferece o proximo passo; a segunda nao.",
    }
)

#: O caso QUASE valido, e ele e o exemplo do proprio plano antigo desta sonda.
#:
#: Os tres nomes de campo do `Judgment` estao ai — `winner`, `scores`,
#: `rationale` —, e nao valida: `scores` e uma LISTA de `CriterionScore`, nao um
#: mapa de criterio para nota. A checagem por presenca de campo que o plano
#: propunha aprovaria isto.
VEREDITO_QUASE = '{"winner": "a", "scores": {"clareza": 2}, "rationale": "ok"}'


def _resposta(texto: str) -> dict:
    return {"choices": [{"message": {"content": texto}}]}


def _com_tool_call(nome: str, argumentos: str = '{"bairro": "Butanta"}') -> dict:
    return {
        "choices": [
            {
                "message": {
                    "content": "",
                    "tool_calls": [
                        {"function": {"name": nome, "arguments": argumentos}}
                    ],
                }
            }
        ]
    }


class Endpoint:
    """Um `chat/completions` de mentira que CONTA as chamadas.

    A contagem e o que permite afirmar que a guarda de custo dispara antes da
    rede. Sem ela, um teste de `SondaPaga` passaria mesmo que a sonda tivesse
    feito as tres chamadas e levantado no fim — que e a versao da guarda que nao
    guarda nada.
    """

    def __init__(self, *respostas: tuple[dict | None, str | None]) -> None:
        self._respostas = list(respostas)
        self.corpos: list[dict] = []

    async def __call__(self, corpo: dict):
        self.corpos.append(corpo)
        return self._respostas.pop(0) if self._respostas else (None, "sem resposta")

    @property
    def chamadas(self) -> int:
        return len(self.corpos)


# ── o veredito: a checagem estrita, que e a razao do modulo ─────────────────


def test_um_veredito_no_schema_passa():
    achado = avaliar_veredito(VEREDITO_BOM)
    assert achado.passou is True
    assert achado.codigo == JURADO
    assert achado.corpo_recusado is None


def test_um_veredito_QUASE_valido_NAO_passa():
    """O caso que a sonda existe para pegar, e o unico que falha em SILENCIO.

    Os tres nomes de campo estao certos e a forma nao. Uma sonda que checasse
    presenca de campo — que e o que o plano original desta sonda propunha —
    aprovaria este JSON, e o modelo aprovado se absteria em massa no lote: o
    parser recusa, o par sai como abstencao, e o relatorio devolve uma taxa de
    vitoria sobre um terco dos pares sem nenhum aviso.

    A distincao tambem tem de aparecer no MOTIVO: `schema-recusou` e uma
    situacao diferente de "ele escreveu prosa", e pede outra acao de quem le.
    """
    achado = avaliar_veredito(VEREDITO_QUASE)

    assert achado.passou is False
    assert achado.motivo == "schema-recusou"
    # E os campos nao estao FALTANDO — e essa a pegadinha.
    assert set(json.loads(VEREDITO_QUASE)) == set(Judgment.model_fields)


def test_prosa_no_lugar_do_veredito_reprova_E_GUARDA_O_CORPO():
    """O corpo recusado e o que faz a tela dizer POR QUE.

    "Este modelo nao serve como jurado" sem mostrar o que ele respondeu obriga a
    pessoa a acreditar. Com as primeiras linhas do que veio, ela ve — e
    geralmente e obvio: o modelo explicou em prosa em vez de devolver o objeto.
    """
    bruto = "Claro! Analisando as duas respostas, a primeira parece melhor..."
    achado = avaliar_veredito(bruto)

    assert achado.passou is False
    assert achado.motivo == "nao-e-json"
    assert achado.corpo_recusado and "Claro!" in achado.corpo_recusado


def test_json_de_outra_coisa_reprova_dizendo_QUAIS_campos_faltam():
    achado = avaliar_veredito('{"melhor": "primeira", "nota": 8}')

    assert achado.passou is False
    assert achado.motivo == "campos-errados"
    assert set(achado.dados["faltando"]) == {"scores", "winner", "rationale"}


def test_cerca_de_markdown_NAO_passa_porque_o_LOTE_nao_tolera():
    """A sonda e tao estrita quanto o lote — nem mais, nem menos.

    O plano antigo tolerava ```json com o argumento de que "o parser de producao
    ja tolera". **Ele nao tolera**: `OpenAICompatBackend.judge` chama
    `schema.model_validate_json(conteudo)` no conteudo CRU, e este teste afirma
    isso diretamente em vez de confiar na leitura.

    Tolerar aqui produziria exatamente o defeito que a sonda existe para
    impedir — aprovado na sonda, reprovado no lote —, e com o agravante de o selo
    verde vir da propria ferramenta.

    Se um dia o lote passar a descascar a cerca, este teste falha e manda a sonda
    descascar tambem. A propriedade a preservar nao e "ser estrita": e ser
    IDENTICA ao lote.
    """
    cercado = f"```json\n{VEREDITO_BOM}\n```"

    with pytest.raises(ValueError):
        Judgment.model_validate_json(cercado)

    assert avaliar_veredito(cercado).passou is False


def test_um_veredito_CORTADO_pelo_teto_de_tokens_nao_culpa_o_modelo():
    """Achado sondando de verdade, com o `smollm2:135m`.

    Ele devolveu JSON perfeitamente bem formado, e `MAX_TOKENS` — uma constante
    NOSSA — cortou no meio. A sonda reprovava com "a resposta nao e JSON: o
    modelo explicou em prosa", que e uma acusacao falsa: nao havia prosa nenhuma,
    e o corpo recusado mostrava um objeto com `scores` e `criterion` no lugar.

    O custo do defeito nao e a frase errada, e a ACAO que ela pede. "Troque de
    jurado" e o oposto de "suba o teto", e quem lesse o painel tiraria do estudo
    um modelo por causa de um numero deste arquivo.

    Reprova de todo jeito — o lote tambem tem teto —, e o motivo e outro.
    """
    cortado = VEREDITO_BOM[: len(VEREDITO_BOM) // 2]

    culpando_o_modelo = avaliar_veredito(cortado)
    assert culpando_o_modelo.motivo == "nao-e-json"

    achado = avaliar_veredito(cortado, truncado=True)
    assert achado.passou is False
    assert achado.motivo == "truncado"
    assert achado.dados["max_tokens"]


async def test_finish_reason_length_chega_ate_o_veredito():
    """O sinal existe na resposta e precisa ATRAVESSAR a coleta.

    O teste acima prova a regra; este prova a fiacao. Sem ela, `truncado`
    ficaria sempre `False` e a regra nunca rodaria — que e o modo de falha mais
    barato de introduzir e o mais dificil de ver, porque nada quebra.
    """
    cortado = VEREDITO_BOM[: len(VEREDITO_BOM) // 2]
    endpoint = Endpoint(
        (_resposta("ok"), None),
        (_com_tool_call("buscar_imoveis"), None),
        (
            {"choices": [{"message": {"content": cortado}, "finish_reason": "length"}]},
            None,
        ),
    )

    aptidao = await sondar(alvo_no_ollama("smollm2:135m"), pedir=endpoint)

    assert aptidao.de(JURADO).motivo == "truncado"


def test_um_veredito_vazio_nao_passa():
    assert avaliar_veredito("").passou is False
    assert avaliar_veredito("   ").motivo == "vazio"


def test_o_prompt_do_jurado_e_o_do_LOTE():
    """A sonda pergunta o que o lote pergunta, e nao uma versao caseira.

    Um pedido curto e proprio aprovaria modelo que falha com a rubrica de
    verdade, que e mais longa e pede mais campos — e a sonda passaria a medir
    outra coisa. O prompt sai de `PairwiseProtocol.render`, o MESMO objeto que o
    estagio `judge` usa.
    """
    system, user = payload_do_jurado()

    assert system == __import__(
        "delphi.rubric", fromlist=["DEFAULT_RUBRIC"]
    ).DEFAULT_RUBRIC.instructions
    for secao in ("# Caso", "# Mensagem", "# Criterios", "# Resposta A", "# Resposta B"):
        assert secao in user


# ── responde ────────────────────────────────────────────────────────────────


def test_um_modelo_que_NAO_responde_nao_passa():
    """Erro de rede reprova a pergunta — e diz que a culpa nao e do modelo.

    "Nao serve de jurado" e propriedade do modelo; "o Ollama caiu" e propriedade
    da tarde. Colapsar os dois faria alguem trocar de modelo para resolver um
    servidor parado, e o motivo e o que separa as duas leituras.
    """
    achado = avaliar_resposta(None, erro="ConnectError: connection refused")

    assert achado.passou is False
    assert achado.motivo == "nao-respondeu"
    assert "connection refused" in achado.dados["erro"]


def test_texto_em_branco_conta_como_NAO_responder():
    """Um candidato que 'responde vazio' produz uma bateria de notas zero.

    Sem erro em lugar nenhum: o turno completa, o `content` vem vazio, e o eixo
    objetivo pontua zero em todos os casos. Tratar string vazia como resposta
    faria a sonda aprovar exatamente esse modelo.
    """
    assert avaliar_resposta("").passou is False
    assert avaliar_resposta("\n  \n").motivo == "vazio"


def test_qualquer_texto_basta_para_RESPONDER():
    """A sonda nao julga QUALIDADE — isso e trabalho da bateria.

    Um criterio de qualidade aqui exigiria um gold set embutido, e transformaria
    a sonda numa terceira implementacao de "rodar a bateria" — que e justamente
    o que este trabalho removeu.
    """
    achado = avaliar_resposta("Bom dia! Temos, sim.")
    assert achado.passou is True
    assert achado.dados["caracteres"] == len("Bom dia! Temos, sim.")


# ── tool call ───────────────────────────────────────────────────────────────


def test_chamar_a_ferramenta_oferecida_passa():
    achado = avaliar_tool_call([{"name": "buscar_imoveis", "arguments": {"bairro": "x"}}])
    assert achado.passou is True
    assert achado.codigo == TOOL_CALL


def test_nao_chamar_nada_reprova():
    assert avaliar_tool_call([]).motivo == "nao-chamou"
    assert avaliar_tool_call(None).passou is False


def test_nao_chamar_mostra_a_prosa_que_imitou_a_ferramenta():
    achado = avaliar_tool_call(
        [], bruto="Vou chamar buscar_imoveis(bairro='Butanta') agora."
    )

    assert achado.motivo == "nao-chamou"
    assert achado.corpo_recusado
    assert "Vou chamar" in achado.corpo_recusado


def test_inventar_OUTRA_ferramenta_reprova():
    """Imitar a forma nao e usar o schema.

    Um modelo que devolve `search_properties` recebeu `buscar_imoveis` e chamou
    outra coisa. No lote isso vira "ferramenta nao registrada" e a resposta sai
    sem o dado que o caso objetivo cobra — com a agravante de PARECER tool call
    em qualquer contagem que olhe so a presenca de `tool_calls`.
    """
    achado = avaliar_tool_call([{"name": "search_properties", "arguments": {}}])

    assert achado.passou is False
    assert achado.motivo == "outra-ferramenta"
    assert achado.dados["chamou"] == ["search_properties"]


def test_um_modelo_SEM_SUPORTE_a_ferramenta_nao_e_relatado_como_falha_da_sonda():
    """Achado sondando de verdade, com o `smollm2:135m`.

    O Ollama devolveu HTTP 400 "does not support tools" — a resposta mais
    definitiva possivel a esta pergunta — e a sonda relatou "a sonda nao chegou a
    rodar: confira se o Ollama esta de pe". O Ollama estava de pe e havia acabado
    de responder; a frase mandava a pessoa investigar o servidor em vez de ler o
    que ele disse.

    Reprova nos dois casos, e o MOTIVO e o que separa "o modelo nao faz" de "eu
    nao consegui perguntar".
    """
    recusa = 'HTTP 400: {"error":{"message":"smollm2:135m does not support tools"}}'
    achado = avaliar_tool_call(None, erro=recusa)

    assert achado.passou is False
    assert achado.motivo == "sem-suporte"
    # E um erro de rede de verdade continua caindo no outro motivo.
    assert avaliar_tool_call(None, erro="ConnectError: refused").motivo == "nao-respondeu"


def test_o_VALOR_do_argumento_nao_reprova():
    """A pergunta e sobre a mecanica da chamada, nao sobre acerto de extracao.

    Reprovar quem chamou certo e escreveu o bairro sem acento mediria a qualidade
    do modelo com um caso unico — que e o que a bateria faz, com 117 casos e
    intervalo, e a sonda nao pretende fazer.
    """
    achado = avaliar_tool_call([{"name": "buscar_imoveis", "arguments": {}}])
    assert achado.passou is True


# ── custo ───────────────────────────────────────────────────────────────────


async def test_sondar_modelo_LOCAL_nao_gasta_dinheiro():
    """Tres geracoes no Ollama, e o alvo diz que sao gratis.

    Duas afirmacoes, e as duas importam. A primeira e que o alvo local nao passa
    pela guarda de custo — sondar nao exige autorizacao nenhuma. A segunda e que
    a resposta CARREGA `free: true`: a tela precisa poder dizer "isto nao custa
    dinheiro" sem inferir do endereco, porque foi a hesitacao razoavel (tudo o
    mais que 'roda' nesta plataforma gasta GPU por horas ou chamada paga) que
    fazia ninguem clicar.
    """
    endpoint = Endpoint(
        (_resposta("Bom dia! Temos tres opcoes."), None),
        (_com_tool_call("buscar_imoveis"), None),
        (_resposta(VEREDITO_BOM), None),
    )

    aptidao = await sondar(alvo_no_ollama("morada-base"), pedir=endpoint)

    assert aptidao.origem == LOCAL
    assert aptidao.gratis is True
    assert aptidao.to_dict()["free"] is True
    assert aptidao.pode_ser_candidato is True
    assert aptidao.pode_ser_jurado is True
    assert endpoint.chamadas == 3


async def test_sondar_REMOTO_sem_autorizacao_nao_faz_requisicao_nenhuma():
    """A guarda de custo dispara ANTES da rede, e por isso ela guarda algo.

    Sondar um provedor remoto sao tres chamadas pagas POR MODELO, e uma tela que
    oferecesse "sondar" numa lista de oito provedores gastaria vinte e quatro num
    clique. Um aviso na tela nao impede isso — quem escreve a proxima tela nao le
    o aviso —, e uma guarda que levanta DEPOIS das chamadas nao impede o gasto.

    A contagem em zero e o que distingue as duas versoes.
    """
    endpoint = Endpoint()
    alvo = Alvo(modelo="gpt-5", base_url="https://api.openai.com/v1", origem=REMOTO)

    with pytest.raises(SondaPaga):
        await sondar(alvo, pedir=endpoint)

    assert endpoint.chamadas == 0


async def test_sondar_remoto_COM_autorizacao_roda():
    """A guarda e uma decisao declarada, nao uma proibicao.

    Sem esta saida, "sondar um jurado remoto antes do lote" seria impossivel — e
    e uma coisa legitima de querer, so nao pode acontecer por acidente.
    """
    endpoint = Endpoint(
        (_resposta("ok"), None),
        (_com_tool_call("buscar_imoveis"), None),
        (_resposta(VEREDITO_BOM), None),
    )
    alvo = Alvo(modelo="gpt-5", base_url="https://api.openai.com/v1", origem=REMOTO)

    aptidao = await sondar(alvo, pedir=endpoint, custo_aceito=True)

    assert aptidao.gratis is False
    assert endpoint.chamadas == 3


# ── a forma da saida ────────────────────────────────────────────────────────


async def test_uma_pergunta_que_falha_NAO_derruba_as_outras_duas():
    """A sonda e um relatorio de tres perguntas.

    Um relatorio que levanta na primeira pergunta ruim nao responde as outras
    duas — e a informacao que sobraria e justamente a que decide se o modelo
    entra no estudo. Mesma regra de `coletar_modelos_do_ollama` em
    `prontidao.py`.
    """
    endpoint = Endpoint(
        (None, "ConnectError: boom"),
        (_com_tool_call("buscar_imoveis"), None),
        (_resposta(VEREDITO_BOM), None),
    )

    aptidao = await sondar(alvo_no_ollama("morada-base"), pedir=endpoint)

    assert [a.codigo for a in aptidao.achados] == [RESPONDE, TOOL_CALL, JURADO]
    assert aptidao.de(RESPONDE).passou is False
    assert aptidao.de(TOOL_CALL).passou is True
    assert aptidao.de(JURADO).passou is True


async def test_o_pedido_do_jurado_leva_o_MESMO_response_format_do_lote():
    """Sondar em condicoes mais DIFICEIS que o lote reprovaria quem passaria.

    `OpenAICompatBackend.judge` pede `json_schema` estrito. Uma sonda que nao
    pedisse mediria o modelo sem a ajuda que ele vai ter no lote, e o falso
    negativo tiraria do estudo um jurado que funciona — que e simetrico e igual
    de caro ao falso positivo.
    """
    endpoint = Endpoint(
        (_resposta("ok"), None),
        (_com_tool_call("buscar_imoveis"), None),
        (_resposta(VEREDITO_BOM), None),
    )

    await sondar(alvo_no_ollama("morada-base"), pedir=endpoint)

    pedido = endpoint.corpos[-1]
    assert pedido["response_format"]["json_schema"]["strict"] is True
    assert pedido["response_format"]["json_schema"]["schema"]["required"]
    # E o modelo vai no corpo em TODAS as tres: sem isso o Ollama sondaria o
    # ultimo modelo carregado, e a resposta seria de outro modelo.
    assert {c.get("model") for c in endpoint.corpos} == {"morada-base"}


async def test_a_sonda_de_um_modelo_AUSENTE_e_resposta_e_nao_erro():
    """Modelo que nao existe no Ollama tem de virar relatorio, nao 500.

    E o caso comum de quem digitou o nome errado, ou de quem apagou o modelo
    depois de configurar. Um 500 aqui apareceria na tela como "erro
    desconhecido", que e a unica coisa pior que uma resposta ruim — e as tres
    perguntas continuam sendo respondidas.

    O motivo e `nao-instalado`, e nao `nao-respondeu`: num 404 a sonda RODOU, e o
    Ollama deu a resposta mais definitiva que existe — este modelo nao esta aqui.
    Chamar isso de "nao respondeu" mandava conferir o servidor, que esta de pe.
    Ver `test_modelo_que_nao_esta_no_ollama_NAO_e_confundido_com_falha`.
    """
    endpoint = Endpoint(
        (None, "HTTP 404: model 'fantasma' not found"),
        (None, "HTTP 404: model 'fantasma' not found"),
        (None, "HTTP 404: model 'fantasma' not found"),
    )

    aptidao = await sondar(alvo_no_ollama("fantasma"), pedir=endpoint)

    assert aptidao.pode_ser_candidato is False
    assert aptidao.pode_ser_jurado is False
    assert all(a.motivo == "nao-instalado" for a in aptidao.achados)


# ── a rota ──────────────────────────────────────────────────────────────────


def test_a_rota_nao_tem_como_pedir_um_alvo_PAGO():
    """A guarda de custo esta no CONTRATO da rota, nao num aviso de tela.

    `PedidoDeSonda` nao tem campo de provedor nem de base URL. Nao existe
    requisicao que faca esta rota gastar dinheiro — nem por engano, nem por uma
    tela futura que resolva "sondar tudo". Um campo a mais aqui e visivel na
    revisao; um aviso na tela nao e lido por quem escreve a tela seguinte.
    """
    from delphi_app.aptidao_api import PedidoDeSonda

    assert set(PedidoDeSonda.model_fields) == {"model"}


def test_a_rota_de_juiz_nao_deixa_credencial_passar(monkeypatch):
    """O que sobrou de `/api/eval/battery`, com a mesma garantia de antes.

    A rota devolve o NOME da variavel de ambiente e um booleano — nunca o valor.
    O teste existe porque acrescentar um campo de diagnostico com a chave dentro
    passaria numa revisao distraida, e o endereco mudou: sem este teste no novo
    endereco, a garantia teria ficado no antigo.
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from delphi_app.aptidao_api import create_aptitude_router

    segredo = "sk-NUNCA-DEVE-APARECER-NA-RESPOSTA"
    monkeypatch.setenv("OPENAI_API_KEY", segredo)
    monkeypatch.setenv("GEMINI_API_KEY", segredo + "-2")
    monkeypatch.setenv("ANTHROPIC_API_KEY", segredo + "-3")

    app = FastAPI()
    app.include_router(create_aptitude_router())
    bruto = TestClient(app).get("/api/aptitude/judge").text

    assert segredo not in bruto


async def test_um_argumento_de_tool_call_invalido_nao_derruba_a_sonda():
    """`arguments` chega como STRING JSON, e o modelo pode devolver lixo.

    Um `json.loads` sem guarda faria a sonda LEVANTAR em vez de reprovar, e o
    stack trace apareceria como falha da plataforma em vez de achado sobre o
    modelo.
    """
    endpoint = Endpoint(
        (_resposta("ok"), None),
        (_com_tool_call("buscar_imoveis", argumentos="{nao e json"), None),
        (_resposta(VEREDITO_BOM), None),
    )

    aptidao = await sondar(alvo_no_ollama("morada-base"), pedir=endpoint)

    # A chamada aconteceu com o nome certo, e e isso que a pergunta mede.
    assert aptidao.de(TOOL_CALL).passou is True


def test_modelo_que_nao_esta_no_ollama_NAO_e_confundido_com_falha():
    """O terceiro caso, e ele parecia o segundo.

    `nao-respondeu` significa "o Ollama nao entregou", e a acao que a frase pede e
    conferir o servidor. Mas 404 quer dizer o contrario: o servidor respondeu, e
    respondeu que o modelo nao esta instalado ali.

    Sondar `claude-sonnet-5` por esta rota devolvia "The probe did not complete:
    HTTP 404" — com o Ollama de pe e tendo dado a resposta mais definitiva
    possivel. E a pessoa nao tinha como descobrir dali que sondar provedor remoto
    nao e oferecido porque custa.

    Mesmo formato dos tres defeitos que este modulo ja corrigiu: a mensagem
    culpava o ambiente por uma limitacao nossa.
    """
    from delphi_app.sonda import _erro_de_rede

    achado = _erro_de_rede("responde", 'HTTP 404: {"error":{"message":"model not found"}}')
    assert achado.motivo == "nao-instalado"
    assert "not installed" in achado.detalhe
    assert "paid calls" in achado.detalhe, (
        "a mensagem precisa dizer POR QUE remoto nao e oferecido"
    )


def test_falha_que_NAO_e_404_continua_sendo_nao_respondeu():
    """Ollama parado e outra coisa, e a acao e outra: subir o servidor.

    Sem esta separacao o conserto acima transformaria toda falha em
    "nao instalado", e quem tem o Ollama caido iria procurar o modelo.
    """
    from delphi_app.sonda import _erro_de_rede

    assert _erro_de_rede("responde", "Connection refused").motivo == "nao-respondeu"
    assert _erro_de_rede("responde", "HTTP 500: boom").motivo == "nao-respondeu"
