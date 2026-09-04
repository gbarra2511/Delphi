import pytest

from delphi_app.tools.catalog import AvailableCitiesExecutor


class _RepoFalso:
    def __init__(self, linhas):
        self._linhas = linhas
        self.chamadas = 0

    async def cities(self):
        self.chamadas += 1
        return self._linhas


@pytest.mark.asyncio
async def test_agrupa_por_cidade_e_finalidade():
    repo = _RepoFalso(
        [
            {
                "city": "Belo Horizonte",
                "state": "MG",
                "purpose": "sale",
                "total": 60,
            },
            {
                "city": "Belo Horizonte",
                "state": "MG",
                "purpose": "rent",
                "total": 45,
            },
            {"city": "Manaus", "state": "AM", "purpose": "rent", "total": 44},
        ]
    )
    resultado = await AvailableCitiesExecutor(repo).run({})

    assert resultado["cities"][0] == {
        "city": "Belo Horizonte",
        "state": "MG",
        "sale": 60,
        "rent": 45,
        "total": 105,
    }
    assert resultado["cities"][1]["city"] == "Manaus"
    assert resultado["cities"][1]["sale"] == 0


@pytest.mark.asyncio
async def test_ordena_por_total_decrescente():
    repo = _RepoFalso(
        [
            {"city": "Recife", "state": "PE", "purpose": "sale", "total": 10},
            {"city": "Goiânia", "state": "GO", "purpose": "sale", "total": 90},
        ]
    )
    cidades = (await AvailableCitiesExecutor(repo).run({}))["cities"]
    assert [c["city"] for c in cidades] == ["Goiânia", "Recife"]


@pytest.mark.asyncio
async def test_catalogo_vazio_devolve_lista_vazia_e_nao_erro():
    # Lista vazia e um fato sobre o catalogo; erro faria o modelo pedir desculpa
    # por uma falha que nao houve.
    assert await AvailableCitiesExecutor(_RepoFalso([])).run({}) == {"cities": []}


@pytest.mark.asyncio
async def test_argumentos_sao_ignorados_sem_quebrar():
    # O modelo as vezes manda argumento inventado numa ferramenta sem parametro.
    repo = _RepoFalso(
        [{"city": "Recife", "state": "PE", "purpose": "rent", "total": 3}]
    )
    assert (await AvailableCitiesExecutor(repo).run({"city": "qualquer"}))["cities"]


@pytest.mark.asyncio
async def test_falha_do_repositorio_vira_payload_de_erro():
    class _Explode:
        async def cities(self):
            raise RuntimeError("banco fora")

    resultado = await AvailableCitiesExecutor(_Explode()).run({})
    assert resultado["error"] == "catalog_unavailable"
