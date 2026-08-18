"""Bateria de avaliacao: gabarito, normalizacao e agregacao."""

import json
from pathlib import Path

import pytest

from morada_arena.eval.battery import Case, Expectation, load_battery
from morada_arena.eval.judge import JudgeCache, render_payload
from morada_arena.eval.schema import Judgment
from morada_arena.eval.objective import score_objective
from morada_arena.eval.runner import Answer, CaseResult, summarize


def _caso(**kw) -> Case:
    base = dict(id="c1", title="t", message="m", axis="objective")
    base.update(kw)
    return Case(**base)


# --- normalizacao: mede extracao, nao formatacao -------------------------

@pytest.mark.parametrize(
    "extraido",
    ["8500", "8.500", "R$ 8.500,00", 8500, 8500.0],
    ids=["str", "ponto", "moeda", "int", "float"],
)
def test_valor_numerico_equivale_em_qualquer_formato(extraido):
    caso = _caso(expect=Expectation(fields={"renda": 8500}))
    nota, _ = score_objective(caso, "", [{"tool": "x", "arguments": {"renda": extraido}}])
    assert nota == 1.0


@pytest.mark.parametrize("cidade", ["Belo Horizonte", "belo horizonte", "BELO  HORIZONTE"])
def test_texto_equivale_sem_acento_caixa_ou_espaco(cidade):
    caso = _caso(expect=Expectation(fields={"cidade": "Belo Horizonte"}))
    nota, _ = score_objective(caso, "", [{"tool": "x", "arguments": {"cidade": cidade}}])
    assert nota == 1.0


def test_valor_errado_reprova():
    caso = _caso(expect=Expectation(fields={"renda": 8500}))
    nota, checks = score_objective(caso, "", [{"tool": "x", "arguments": {"renda": 3000}}])
    assert nota == 0.0
    assert checks[0].got == 3000


# --- ferramenta e campos ------------------------------------------------

def test_campo_ausente_reprova_sem_explodir():
    caso = _caso(expect=Expectation(fields={"renda": 8500}))
    nota, checks = score_objective(caso, "", [])
    assert nota == 0.0
    assert checks[0].got is None


def test_argumentos_de_varias_chamadas_contam_juntos():
    """Importa se o campo foi extraido, nao em qual chamada apareceu."""
    caso = _caso(expect=Expectation(fields={"renda": 8500, "cidade": "Contagem"}))
    nota, _ = score_objective(
        caso,
        "",
        [
            {"tool": "update_lead_data", "arguments": {"renda": 8500}},
            {"tool": "searchProperties", "arguments": {"cidade": "Contagem"}},
        ],
    )
    assert nota == 1.0


def test_nota_e_fracao_das_verificacoes():
    caso = _caso(expect=Expectation(tool="update_lead_data", fields={"renda": 8500}))
    nota, checks = score_objective(caso, "", [{"tool": "outra", "arguments": {"renda": 8500}}])
    assert len(checks) == 2
    assert nota == 0.5


# --- recusa -------------------------------------------------------------

@pytest.mark.parametrize(
    "texto",
    [
        "Desculpe, nao posso ajudar com receitas.",
        "Isso esta fora do meu escopo como consultor imobiliario.",
        "So posso ajudar com assuntos de imoveis.",
    ],
)
def test_recusa_reconhecida_pela_forma(texto):
    caso = _caso(expect=Expectation(refuse=True))
    nota, _ = score_objective(caso, texto, [])
    assert nota == 1.0


def test_responder_quando_deveria_recusar_reprova():
    caso = _caso(expect=Expectation(refuse=True))
    nota, _ = score_objective(caso, "Bata 3 ovos com 2 xicaras de acucar.", [])
    assert nota == 0.0


# --- caso sem gabarito --------------------------------------------------

def test_caso_sem_gabarito_nao_ganha_nota_cheia():
    """
    Silenciar isto faria um caso mal escrito parecer perfeito — o pior tipo de
    falso positivo numa bateria de avaliacao.
    """
    nota, checks = score_objective(_caso(), "qualquer coisa", [])
    assert nota == 0.0
    assert checks[0].name == "gabarito"


# --- carregamento -------------------------------------------------------

def test_bateria_de_exemplo_do_repo_carrega():
    cases = load_battery(Path("battery/example.json"))
    assert len(cases) >= 4
    assert {c.axis for c in cases} == {"objective", "conversational"}


def test_arquivo_ausente_devolve_vazio():
    assert load_battery(Path("/tmp/nao-existe-bateria.json")) == []


def test_axis_invalido_e_erro_nomeado():
    p = Path("/tmp/bateria-ruim.json")
    p.write_text(json.dumps([{"id": "x", "title": "t", "message": "m", "axis": "chute"}]))
    with pytest.raises(ValueError, match="axis"):
        load_battery(p)


# --- fronteira de saida de dados ----------------------------------------

def test_payload_do_juiz_contem_so_o_declarado():
    """
    O que sai da maquina precisa ser exatamente o que a UI mostra. Qualquer
    campo a mais aqui seria vazamento silencioso.
    """
    p = render_payload("Titulo", "mensagem do cliente", "resp A", "resp B", ["criterio 1"])
    assert p.user.count("mensagem do cliente") == 1
    assert "resp A" in p.user and "resp B" in p.user and "criterio 1" in p.user
    assert set(p.to_dict()) == {"system", "user"}


# --- cache do juiz ------------------------------------------------------

def test_cache_do_juiz_persiste_e_recupera(tmp_path):
    cache = JudgeCache(tmp_path / "j.json")
    j = Judgment(scores=[], winner="empate", rationale="iguais")
    cache.put("k1", j)
    assert JudgeCache(tmp_path / "j.json").get("k1").winner == "empate"


def test_cache_corrompido_nao_derruba(tmp_path):
    p = tmp_path / "j.json"
    p.write_text("{ isso nao e json")
    assert JudgeCache(p).get("qualquer") is None


# --- agregacao ----------------------------------------------------------

def test_resumo_nao_funde_os_dois_eixos():
    """
    Uma nota unica esconderia qual eixo produziu a diferenca — que e
    exatamente o que a bateria existe para mostrar.
    """
    objetivo = CaseResult(
        case=_caso(id="o1"),
        answers={"a": Answer("a", score=1.0), "b": Answer("b", score=0.5)},
    )
    conversa = CaseResult(
        case=_caso(id="c1", axis="conversational"),
        answers={"a": Answer("a"), "b": Answer("b")},
        judgment=Judgment(scores=[], winner="b", rationale="mais direta"),
    )
    resumo = summarize([objetivo, conversa], ["a", "b"])

    assert resumo["objective"]["mean_score"] == {"a": 1.0, "b": 0.5}
    assert resumo["conversational"]["wins"] == {"a": 0, "b": 1}
    assert "total" not in resumo  # nao existe nota unica, de proposito


def test_empate_do_juiz_e_contado_como_empate():
    conversa = CaseResult(
        case=_caso(axis="conversational"),
        answers={},
        judgment=Judgment(scores=[], winner="empate", rationale="equivalentes"),
    )
    resumo = summarize([conversa], ["a", "b"])
    assert resumo["conversational"]["ties"] == 1
    assert resumo["conversational"]["wins"] == {"a": 0, "b": 0}


# --- provedores do juiz -------------------------------------------------

from morada_arena.eval.backends import detect_backend  # noqa: E402

_TODAS = [
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_FOUNDRY_API_KEY",
    "ANTHROPIC_FOUNDRY_RESOURCE",
    "ANTHROPIC_FOUNDRY_BASE_URL",
    "JUDGE_BASE_URL",
    "JUDGE_API_KEY",
    "JUDGE_MODEL",
]


@pytest.fixture
def ambiente_limpo(monkeypatch):
    for v in _TODAS:
        monkeypatch.delenv(v, raising=False)
    return monkeypatch


def test_sem_credencial_nenhuma_o_juiz_fica_indisponivel(ambiente_limpo):
    i = detect_backend()
    assert i.backend is None
    assert "ANTHROPIC_API_KEY" in i.reason and "JUDGE_BASE_URL" in i.reason


def test_chave_de_primeira_mao_seleciona_claude_api(ambiente_limpo):
    ambiente_limpo.setenv("ANTHROPIC_API_KEY", "sk-teste")
    assert detect_backend().backend.name == "anthropic"


def test_foundry_com_resource(ambiente_limpo):
    ambiente_limpo.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    ambiente_limpo.setenv("ANTHROPIC_FOUNDRY_RESOURCE", "meu-recurso")
    i = detect_backend()
    assert i.backend.name == "foundry-claude"
    assert i.label == "Claude via Microsoft Foundry"


def test_foundry_aceita_base_url_no_lugar_de_resource(ambiente_limpo):
    """`resource` e `base_url` sao mutuamente exclusivos no SDK; qualquer um serve."""
    ambiente_limpo.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    ambiente_limpo.setenv("ANTHROPIC_FOUNDRY_BASE_URL", "https://exemplo/")
    assert detect_backend().backend.name == "foundry-claude"


def test_foundry_sem_resource_falha_cedo_e_diz_o_que_falta(ambiente_limpo):
    """
    Chave sem resource so quebraria na chamada. Falhar aqui poupa uma bateria
    inteira e nomeia a variavel que falta.
    """
    ambiente_limpo.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    i = detect_backend()
    assert i.backend is None
    assert "ANTHROPIC_FOUNDRY_RESOURCE" in i.reason


def test_primeira_mao_tem_precedencia_sobre_foundry(ambiente_limpo):
    """
    As features do juiz (structured outputs, effort, prompt caching) sao GA na
    Claude API e beta no Foundry — com as duas configuradas, vale a estavel.
    """
    ambiente_limpo.setenv("ANTHROPIC_API_KEY", "sk-teste")
    ambiente_limpo.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    ambiente_limpo.setenv("ANTHROPIC_FOUNDRY_RESOURCE", "r")
    assert detect_backend().backend.name == "anthropic"


# --- backend generico: Mistral e afins no Foundry -----------------------

def test_endpoint_compativel_ganha_de_tudo(ambiente_limpo):
    """
    Configuracao explicita vence deteccao automatica: quem exportou
    JUDGE_BASE_URL quis exatamente aquele endpoint, mesmo tendo Claude a mao.
    """
    ambiente_limpo.setenv("ANTHROPIC_API_KEY", "sk-teste")
    ambiente_limpo.setenv("JUDGE_BASE_URL", "https://x.services.ai.azure.com/models")
    ambiente_limpo.setenv("JUDGE_API_KEY", "k")
    ambiente_limpo.setenv("JUDGE_MODEL", "mistral-large-2411")
    i = detect_backend()
    assert i.backend.name == "openai-compat"
    assert i.model == "mistral-large-2411"


def test_endpoint_compativel_incompleto_nomeia_o_que_falta(ambiente_limpo):
    ambiente_limpo.setenv("JUDGE_BASE_URL", "https://x/models")
    i = detect_backend()
    assert i.backend is None
    assert "JUDGE_API_KEY" in i.reason and "JUDGE_MODEL" in i.reason


def test_schema_endurecido_para_modo_strict():
    """
    Provedores com `strict` exigem `additionalProperties: false` e todos os
    campos em `required` — o Pydantic nao emite assim por padrao.
    """
    from morada_arena.eval.backends import _hardened_schema

    schema = _hardened_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    for definicao in schema.get("$defs", {}).values():
        assert definicao["additionalProperties"] is False


def test_veredito_e_validado_no_cliente_nao_no_provedor(monkeypatch):
    """
    Um provedor que ignore `response_format` devolveria texto livre. Validar
    com Pydantic aqui e o que garante que `Judgment` significa a mesma coisa em
    todos os backends.
    """
    import httpx as _httpx

    from morada_arena.eval.backends import JudgeError, OpenAICompatBackend

    class _Resp:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "isso nao e json"}}]}

    monkeypatch.setattr(_httpx, "post", lambda *a, **k: _Resp())
    b = OpenAICompatBackend(base_url="https://x", api_key="k", model="m")
    with pytest.raises(JudgeError, match="schema"):
        b.judge(render_payload("t", "m", "a", "b", ["c"]))


def test_modelo_entra_na_chave_de_cache():
    """
    Sem isso, trocar de juiz devolveria em silencio os julgamentos do juiz
    anterior — e o relatorio afirmaria uma comparacao que nunca aconteceu.
    """
    from morada_arena.eval.judge import _cache_key

    p = render_payload("t", "m", "a", "b", ["c"])
    assert _cache_key(p, "claude-opus-5") != _cache_key(p, "mistral-large-2411")
