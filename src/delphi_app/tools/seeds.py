"""Ferramentas-semente: Aurora Fibra, a empresa ficticia do perfil de referencia.

**Nao sao as ferramentas de nenhum estudo real.** Este arquivo e versionado e
publico; o schema de API de um cliente nao pertence a ele. Ferramentas de estudo
com dado sensivel vivem no PERFIL, que fica fora do versionamento — mesma regra
da rubrica e da bateria (spec 1 §9.3).

O que vive aqui e o mecanismo demonstrado: schemas com `required` de verdade,
mocks que respondem aos argumentos, e o par de duas etapas que exercita catalogo
seguido de escolha.
"""

from __future__ import annotations

from delphi_app.tools.registry import ToolDefinition

#: Catalogo de midias da Aurora. Duas etapas: `discoverAvailableMedias` lista, e
#: `present_property` recebe as ordens escolhidas. E o padrao mais discriminante
#: que existe, porque exige casar semantica ("planta") com indice.
_CATALOGO = {
    "imoveis": {
        "PLANO-600": {
            "nome": "Plano Avancado 600 Mbps",
            "midias": [
                {"ordem": 1, "tipo": "foto", "categoria": "Roteador dual-band",
                 "mime": "image/png", "arquivo": "roteador-dual.png"},
                {"ordem": 2, "tipo": "grafico", "categoria": "Comparativo de velocidade",
                 "mime": "image/png", "arquivo": "velocidades.png"},
                {"ordem": 3, "tipo": "documento", "categoria": "Contrato modelo",
                 "mime": "application/pdf", "arquivo": "contrato-600.pdf"},
            ],
        },
        "PLANO-1G": {
            "nome": "Plano Ultra 1 Gbps",
            "midias": [
                {"ordem": 1, "tipo": "foto", "categoria": "Roteador Wi-Fi 6",
                 "mime": "image/png", "arquivo": "roteador-wifi6.png"},
                {"ordem": 2, "tipo": "video", "categoria": "Instalacao passo a passo",
                 "mime": "video/mp4", "arquivo": "instalacao.mp4"},
            ],
        },
    }
}

_PLANOS = {
    "itens": [
        {"id": "PLANO-300", "nome": "Essencial", "velocidade": "300 Mbps",
         "preco": 89.90, "roteador": "basico"},
        {"id": "PLANO-600", "nome": "Avancado", "velocidade": "600 Mbps",
         "preco": 129.90, "roteador": "dual-band"},
        {"id": "PLANO-1G", "nome": "Ultra", "velocidade": "1 Gbps",
         "preco": 199.90, "roteador": "Wi-Fi 6"},
    ],
    "filtros": ["nome", "preco", "velocidade"],
}

_FICHAS = {
    "fichas": {
        item["id"]: {**item, "franquia": "ilimitada", "upload": "igual ao download"}
        for item in _PLANOS["itens"]
    }
}


SEED_TOOLS: list[ToolDefinition] = [
    ToolDefinition(
        name="searchPlans",
        description="Busca planos de internet disponiveis.",
        parameters={
            "type": "object",
            "properties": {
                "nome": {
                    "type": "string",
                    "description": (
                        "Nome comercial exato do plano. Omitir quando o cliente "
                        "nao tiver preferencia por nome."
                    ),
                },
                "preco": {"type": "number", "description": "Preco maximo em reais"},
                "velocidade": {"type": "string", "description": "Velocidade desejada"},
            },
            # Vazio de proposito: o dataset real mostra buscas com um filtro so.
            "required": [],
        },
        mock_result={},
        mock_handler="buscar",
        mock_data=_PLANOS,
    ),
    ToolDefinition(
        name="getPlanDetails",
        description="Detalhes completos de um ou mais planos.",
        parameters={
            "type": "object",
            "properties": {
                "ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Identificadores dos planos",
                }
            },
            "required": ["ids"],
        },
        mock_result={},
        mock_handler="detalhes",
        mock_data=_FICHAS,
    ),
    ToolDefinition(
        name="updateCustomerData",
        description="Atualiza os dados cadastrais do cliente na conversa.",
        parameters={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Nome do cliente"},
                "email": {"type": "string", "description": "E-mail"},
                "phoneNumber": {"type": "string", "description": "Telefone"},
            },
            "required": [],
        },
        mock_result={},
        mock_handler="confirmar",
    ),
    ToolDefinition(
        name="discoverAvailableMedias",
        description="Lista as midias disponiveis de um plano, com tipo, ordem e categoria.",
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Identificador do plano"}
            },
            "required": ["id"],
        },
        mock_result="Nenhuma midia encontrada.",
        mock_handler="catalogo_de_midias",
        mock_data=_CATALOGO,
    ),
    ToolDefinition(
        name="present_property",
        description=(
            "Mostra ao cliente as midias escolhidas. `orders` sao as ordens (O) "
            "obtidas em discoverAvailableMedias."
        ),
        parameters={
            "type": "object",
            "properties": {
                "property_id": {"type": "string", "description": "Identificador do plano"},
                "orders": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Ordens das midias a apresentar",
                },
            },
            "required": ["property_id", "orders"],
        },
        mock_result={},
        mock_handler="apresentar_imovel",
        mock_data=_CATALOGO,
    ),
]
