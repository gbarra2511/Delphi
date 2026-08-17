"""Ferramentas-semente, derivadas das funcoes vistas no dataset Morada/UFMG."""

from __future__ import annotations

from morada_arena.tools.registry import ToolDefinition

SEED_TOOLS: list[ToolDefinition] = [
    ToolDefinition(
        name="update_lead_data",
        description="Atualiza os dados cadastrais do lead na conversa.",
        parameters={
            "type": "object",
            "properties": {
                "nome": {"type": "string", "description": "Nome do lead"},
                "renda": {"type": "number", "description": "Renda mensal em reais"},
                "score": {"type": "integer", "description": "Score de credito"},
                "cidade": {"type": "string", "description": "Cidade de interesse"},
            },
            "required": [],
        },
        mock_result={"status": "ok", "atualizado": True},
    ),
    ToolDefinition(
        name="searchProperties",
        description="Busca imoveis disponiveis por cidade e faixa de preco.",
        parameters={
            "type": "object",
            "properties": {
                "cidade": {"type": "string", "description": "Cidade do imovel"},
                "preco_max": {"type": "number", "description": "Preco maximo em reais"},
                "quartos": {"type": "integer", "description": "Numero minimo de quartos"},
            },
            "required": ["cidade"],
        },
        mock_result={
            "total": 3,
            "imoveis": [
                {"id": "AP-001", "titulo": "Apartamento 2 quartos", "preco": 385000},
                {"id": "AP-002", "titulo": "Apartamento 3 quartos", "preco": 470000},
                {"id": "CA-003", "titulo": "Casa em condominio", "preco": 620000},
            ],
        },
    ),
    ToolDefinition(
        name="getPropertiesDetails",
        description="Retorna os detalhes completos de um imovel pelo identificador.",
        parameters={
            "type": "object",
            "properties": {"id": {"type": "string", "description": "Identificador do imovel"}},
            "required": ["id"],
        },
        mock_result={
            "id": "AP-001",
            "titulo": "Apartamento 2 quartos",
            "preco": 385000,
            "area_m2": 62,
            "vagas": 1,
            "aceita_pet": True,
            "aceita_fgts": True,
        },
    ),
    ToolDefinition(
        name="discoverAvailableMedias",
        description="Lista fotos, plantas e videos disponiveis de um imovel.",
        parameters={
            "type": "object",
            "properties": {"id": {"type": "string", "description": "Identificador do imovel"}},
            "required": ["id"],
        },
        mock_result={"fotos": 12, "plantas": 2, "videos": 1},
    ),
]
