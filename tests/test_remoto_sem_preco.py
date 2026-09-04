"""Ter destino remoto e saber quanto ele custa sao dois fatos, nao um.

O perfil exigia `price` sempre que declarava `remote`, com esta razao — boa:
"custo reportado sem fonte e data nao e verificavel em seis meses, e o
roteamento inteiro se justifica por custo".

A regra continua valendo para quem AFIRMA custo. O que ela nao pode continuar
fazendo e impedir de declarar o destino: numa demonstracao em que a economia nao
vai ao palco, a alternativa era omitir `remote` — e ai a tela avisa "nenhum
destino remoto disponivel", que e ruido sobre uma configuracao correta.

Preco AUSENTE e diferente de preco INCOMPLETO. Ausente e "nao afirmo custo";
incompleto e um numero sem procedencia, e esse continua sendo recusado.
"""

import pytest

from delphi.profile import ProfileError, _parse_remote


def test_remoto_sem_bloco_de_preco_e_aceito():
    alvo = _parse_remote(
        {"key": "remoto", "backend": "foundry-openai", "model": "gpt-5.6-sol"}
    )
    assert alvo is not None
    assert alvo.backend == "foundry-openai"
    assert alvo.model == "gpt-5.6-sol"
    assert alvo.price is None


def test_preco_ausente_some_do_to_dict_em_vez_de_virar_nulo():
    # A tela distingue "sem afirmacao de custo" de "custo nulo". Emitir
    # `price: null` faria a segunda leitura parecer possivel.
    alvo = _parse_remote({"backend": "foundry-openai", "model": "m"})
    assert "price" not in alvo.to_dict()


def test_preco_incompleto_continua_recusado():
    # Numero sem fonte e sem data e exatamente o que a regra existe para barrar.
    with pytest.raises(ProfileError, match="source"):
        _parse_remote(
            {
                "backend": "openai",
                "model": "m",
                "price": {"input_per_mtok": 1.0, "output_per_mtok": 2.0},
            }
        )


def test_preco_completo_continua_funcionando():
    alvo = _parse_remote(
        {
            "backend": "anthropic",
            "model": "claude-sonnet-5",
            "price": {
                "input_per_mtok": 3.0,
                "output_per_mtok": 15.0,
                "currency": "USD",
                "source": "https://exemplo/precos",
                "retrieved_at": "2026-09-04",
            },
        }
    )
    assert alvo.price is not None
    assert alvo.price.input_per_mtok == 3.0
    assert alvo.to_dict()["price"]["output_per_mtok"] == 15.0


def test_preco_nao_numerico_continua_recusado():
    with pytest.raises(ProfileError, match="[Tt]abela de preco invalida"):
        _parse_remote(
            {
                "backend": "openai",
                "model": "m",
                "price": {
                    "input_per_mtok": "PREENCHER",
                    "output_per_mtok": 2.0,
                    "source": "s",
                    "retrieved_at": "d",
                },
            }
        )


def test_sem_bloco_remote_continua_devolvendo_none():
    assert _parse_remote(None) is None
    assert _parse_remote({}) is None
