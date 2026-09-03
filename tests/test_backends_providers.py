"""Os tres provedores de juiz: Anthropic, OpenAI e Gemini.

Nenhum teste toca a rede. O que se afirma aqui e a RESOLUCAO — qual backend
sai de qual ambiente, com qual modelo e qual familia — porque e nisso que um
erro passa despercebido: um assento do juri que pediu Gemini e recebeu Claude
julga igual, responde igual e mente no manifesto.
"""

import pytest

from delphi.backends import (
    FAMILY_OF,
    PROVIDERS,
    ClaudeBackend,
    JudgeError,
    OpenAICompatBackend,
    available_providers,
    build_backend,
    detect_backend,
)

#: Toda variavel que a deteccao le. O ambiente da maquina de quem roda o teste
#: tem chave de verdade — sem limpar, o resultado depende de quem roda.
_TODAS = (
    "JUDGE_PROVIDER",
    "JUDGE_BASE_URL", "JUDGE_API_KEY", "JUDGE_MODEL",
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_FOUNDRY_API_KEY", "ANTHROPIC_FOUNDRY_RESOURCE", "ANTHROPIC_FOUNDRY_BASE_URL",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY", "GOOGLE_API_KEY",
    "JUDGE_CLAUDE_MODEL", "JUDGE_OPENAI_MODEL", "JUDGE_GEMINI_MODEL",
)


@pytest.fixture
def env(monkeypatch):
    """Ambiente limpo. Devolve uma funcao que define variaveis."""
    for nome in _TODAS:
        monkeypatch.delenv(nome, raising=False)
    return lambda **kv: [monkeypatch.setenv(k, v) for k, v in kv.items()]


# ── o registro ───────────────────────────────────────────────────────────


def test_the_three_providers_are_registered():
    assert [p.name for p in PROVIDERS] == ["anthropic", "openai", "gemini"]


def test_each_provider_declares_a_distinct_family():
    """Familia e o campo que a regra do juri usa (§6.2).

    Se dois provedores declarassem a mesma familia, a checagem de composicao
    passaria a aprovar um painel correlacionado.
    """
    familias = [p.family for p in PROVIDERS]
    assert len(set(familias)) == len(familias)


def test_the_family_map_covers_every_provider():
    assert {p.name for p in PROVIDERS} <= set(FAMILY_OF)
    assert FAMILY_OF["foundry-openai"] == "openai"
    assert FAMILY_OF["foundry-claude"] == "anthropic"


# ── construcao por nome ──────────────────────────────────────────────────


def test_openai_builds_a_chat_completions_backend(env):
    env(OPENAI_API_KEY="sk-teste")
    b = build_backend("openai")
    assert isinstance(b, OpenAICompatBackend)
    assert b.base_url == "https://api.openai.com/v1"
    assert b.api_key == "sk-teste"


def test_gemini_goes_through_the_openai_compatible_layer(env):
    """Sem SDK proprio: menos uma dependencia e menos um caminho de erro.

    A validacao do veredito e feita com Pydantic no cliente de qualquer forma,
    entao um provedor que ignore `response_format` falha alto.
    """
    env(GEMINI_API_KEY="AIza-teste")
    b = build_backend("gemini")
    assert isinstance(b, OpenAICompatBackend)
    assert "generativelanguage.googleapis.com" in b.base_url


def test_anthropic_uses_its_own_sdk(env):
    """Structured outputs, effort e prompt caching sao GA no SDK proprio."""
    env(ANTHROPIC_API_KEY="sk-ant-teste")
    assert isinstance(build_backend("anthropic"), ClaudeBackend)


def test_gemini_accepts_the_google_api_key_alias(env):
    env(GOOGLE_API_KEY="AIza-teste")
    assert build_backend("gemini").api_key == "AIza-teste"


def test_an_explicit_model_wins_over_the_default(env):
    env(OPENAI_API_KEY="sk-teste")
    assert build_backend("openai", "gpt-4.1-mini").model == "gpt-4.1-mini"


def test_foundry_openai_is_a_named_compatible_backend(env):
    env(
        JUDGE_BASE_URL="https://example.services.ai.azure.com/openai/v1",
        JUDGE_API_KEY="foundry-test",
        JUDGE_MODEL="gpt-sol-deployment",
    )
    b = build_backend("foundry-openai")
    assert isinstance(b, OpenAICompatBackend)
    assert b.base_url == "https://example.services.ai.azure.com/openai/v1"
    assert b.model == "gpt-sol-deployment"


def test_the_env_override_wins_over_the_default(env):
    """Nome de modelo envelhece mais rapido que codigo; o override existe para
    que trocar de juiz nao precise de commit."""
    env(GEMINI_API_KEY="k", JUDGE_GEMINI_MODEL="gemini-3-pro")
    assert build_backend("gemini").model == "gemini-3-pro"


def test_building_a_provider_without_a_key_names_the_variable(env):
    """A mensagem tem que dizer O QUE exportar — 'sem credencial' manda a
    pessoa procurar na documentacao."""
    with pytest.raises(JudgeError, match="OPENAI_API_KEY"):
        build_backend("openai")


def test_an_unknown_provider_lists_the_known_ones(env):
    with pytest.raises(JudgeError, match="gemini"):
        build_backend("llama-caseiro")


# ── deteccao automatica ──────────────────────────────────────────────────


def test_with_no_credential_the_reason_lists_every_option(env):
    info = detect_backend()
    assert info.backend is None
    for esperado in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
        assert esperado in info.reason


def test_detection_picks_the_only_configured_provider(env):
    env(GEMINI_API_KEY="k")
    info = detect_backend()
    assert info.provider == "gemini"
    assert info.also_available == ()


def test_precedence_is_documented_order_not_luck(env):
    """Com as tres chaves no shell — o caso comum —, Claude ganha."""
    env(ANTHROPIC_API_KEY="a", OPENAI_API_KEY="o", GEMINI_API_KEY="g")
    assert detect_backend().provider == "anthropic"


def test_the_alternatives_are_disclosed_not_hidden(env):
    """"Qual juiz rodou" e dado do experimento.

    Com duas chaves configuradas, silenciar a alternativa esconde por que o run
    de hoje tem outro juiz que o de ontem.
    """
    env(ANTHROPIC_API_KEY="a", OPENAI_API_KEY="o", GEMINI_API_KEY="g")
    assert set(detect_backend().also_available) == {"openai", "gemini"}


def test_judge_provider_overrides_the_precedence(env):
    """A precedencia resolve o empate; ela nao pode ser a unica palavra."""
    env(ANTHROPIC_API_KEY="a", OPENAI_API_KEY="o", JUDGE_PROVIDER="openai")
    info = detect_backend()
    assert info.provider == "openai"
    assert isinstance(info.backend, OpenAICompatBackend)


def test_judge_provider_pointing_at_a_missing_key_fails_loudly(env):
    """Pedir explicitamente e nao ter credencial nao pode cair no proximo da
    fila: quem escreveu `JUDGE_PROVIDER=gemini` nao quis Claude."""
    env(ANTHROPIC_API_KEY="a", JUDGE_PROVIDER="gemini")
    info = detect_backend()
    assert info.backend is None
    assert "GEMINI_API_KEY" in info.reason


def test_an_explicit_compat_endpoint_still_wins(env):
    env(JUDGE_BASE_URL="http://localhost:8080/v1", JUDGE_API_KEY="k",
        JUDGE_MODEL="qwen", ANTHROPIC_API_KEY="a")
    info = detect_backend()
    assert info.provider == "compat"
    assert info.backend.model == "qwen"


def test_available_providers_never_returns_a_credential(env):
    env(OPENAI_API_KEY="sk-segredo", GEMINI_API_KEY="AIza-segredo")
    saida = available_providers()
    assert set(saida) == {"openai", "gemini"}
    assert "sk-segredo" not in " ".join(saida)


# ── rotulo ───────────────────────────────────────────────────────────────


def test_a_known_provider_gets_a_friendly_label(env):
    """`gpt-5 (api.openai.com)` esta correto e e cru para um provedor que tem
    nome."""
    env(OPENAI_API_KEY="k")
    assert build_backend("openai").label.startswith("OpenAI · ")


def test_an_arbitrary_endpoint_still_shows_the_host(env):
    """Sem nome conhecido, o host e a informacao que identifica o destino."""
    b = OpenAICompatBackend(base_url="http://localhost:8080/v1", api_key="k", model="qwen")
    assert "localhost" in b.label
