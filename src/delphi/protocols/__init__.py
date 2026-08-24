"""Protocolos de julgamento — o ponto de extensao do framework.

Trocar de protocolo e escolher outro, nao reescrever o juiz. O contrato esta
em `base.JudgeProtocol`.
"""

from delphi.protocols.pointwise import PointwiseProtocol
from delphi.protocols.base import (
    INCONSISTENT,
    ORDER_AB,
    ORDER_BA,
    TIE,
    WINNER_A,
    WINNER_B,
    JudgeProtocol,
    JudgeReply,
    JudgeRequest,
    Verdict,
)
from delphi.protocols.jury import JuryProtocol
from delphi.protocols.pairwise import PairwiseProtocol

__all__ = [
    "INCONSISTENT",
    "PointwiseProtocol",
    "ORDER_AB",
    "ORDER_BA",
    "TIE",
    "WINNER_A",
    "WINNER_B",
    "JudgeProtocol",
    "JudgeReply",
    "JudgeRequest",
    "JuryProtocol",
    "PairwiseProtocol",
    "Verdict",
]
