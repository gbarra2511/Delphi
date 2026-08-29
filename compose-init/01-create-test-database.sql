-- Banco EXCLUSIVO de testes, separado do de uso.
--
-- Separado porque a suite de integracao cria e derruba schema livremente. Se ela
-- rodasse no mesmo banco em que voce conversa na Arena, um teste mal escrito
-- levaria as suas conversas com ele — e o dano apareceria como "sumiu tudo",
-- sem ninguem ligar a causa ao `pytest` que rodou antes.

CREATE DATABASE delphi_test OWNER delphi;
