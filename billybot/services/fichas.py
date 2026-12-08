"""
fichas.py - A ficha criada pelo jogador (dados, visual e habilidades) no banco.

Não confundir com `personagens.py`, que guarda o estado de JOGO do personagem
(saúde, status, local e inventário). Criar a ficha também cria esse personagem.
"""

import sqlite3

from billybot.core.ficha_regras import HABILIDADES
from billybot.services.banco import Banco

# Colunas de texto/número da ficha (as habilidades vêm de HABILIDADES)
COLUNAS_DADOS = (
    "nome", "idade", "trabalho", "historia", "experiencias", "vicios",
    "cabelo", "caracteristicas_faciais", "caracteristicas_corporais", "vestimenta",
    "acessorios", "tatuagens", "referencias",
)


class NomeEmUso(Exception):
    """Já existe outro personagem com este nome."""


class FichaExistente(Exception):
    """O jogador já tem ficha."""


class Fichas:
    def __init__(self, banco: Banco):
        self.banco = banco

    async def obter(self, discord_id: int):
        return await self.banco.consultar_um("SELECT * FROM fichas WHERE discord_id = ?", (discord_id,))

    async def nome_em_uso(self, nome: str) -> bool:
        achou = await self.banco.consultar_um("SELECT 1 AS x FROM fichas WHERE nome = ? COLLATE NOCASE", (nome,))
        return achou is not None

    async def salvar(self, discord_id: int, dados: dict, habilidades: dict, estados_iniciais: dict | None = None):
        """Grava a ficha, cria o personagem de jogo (saúde cheia) e os estados de humor iniciais.

        Tudo em uma transação: se algo falhar, nada é gravado.
        Erros: FichaExistente (o jogador já tem ficha) e NomeEmUso.
        """
        colunas = COLUNAS_DADOS + HABILIDADES
        valores = [dados.get(c) for c in COLUNAS_DADOS] + [habilidades[h] for h in HABILIDADES]

        def operacao(conexao):
            if conexao.execute("SELECT 1 FROM fichas WHERE discord_id = ?", (discord_id,)).fetchone():
                raise FichaExistente(discord_id)
            if conexao.execute("SELECT 1 FROM fichas WHERE nome = ? COLLATE NOCASE", (dados["nome"],)).fetchone():
                raise NomeEmUso(dados["nome"])
            try:
                conexao.execute(
                    f"INSERT INTO fichas (discord_id, {', '.join(colunas)}) "
                    f"VALUES (?, {', '.join('?' * len(colunas))})",
                    (discord_id, *valores),
                )
            except sqlite3.IntegrityError as erro:  # duas criações ao mesmo tempo com o mesmo nome
                raise NomeEmUso(dados["nome"]) from erro
            conexao.execute(
                """INSERT INTO jogadores (discord_id, personagem, saude) VALUES (?, ?, 100)
                   ON CONFLICT(discord_id) DO UPDATE SET personagem = excluded.personagem""",
                (discord_id, dados["nome"]),
            )
            for variavel, valor in (estados_iniciais or {}).items():
                conexao.execute(
                    "INSERT OR REPLACE INTO estados (discord_id, variavel, valor) VALUES (?, ?, ?)",
                    (discord_id, variavel, valor),
                )

        await self.banco.executar(operacao)
        return await self.obter(discord_id)

    async def definir_cargo(self, discord_id: int, cargo_id: int):
        await self.banco.executar(lambda c: c.execute(
            "UPDATE fichas SET cargo_id = ? WHERE discord_id = ?", (cargo_id, discord_id)))

    async def definir_mensagem(self, discord_id: int, mensagem_id: int):
        await self.banco.executar(lambda c: c.execute(
            "UPDATE fichas SET mensagem_id = ? WHERE discord_id = ?", (mensagem_id, discord_id)))

    async def apagar(self, discord_id: int):
        """Apaga a ficha e os estados de humor (para o jogador criar de novo).

        Mantém o inventário, a saúde e a memória de escolhas. Retorna a ficha apagada (ou None).
        """
        antiga = await self.obter(discord_id)
        if antiga is None:
            return None

        def operacao(conexao):
            conexao.execute("DELETE FROM fichas WHERE discord_id = ?", (discord_id,))
            conexao.execute("DELETE FROM estados WHERE discord_id = ?", (discord_id,))

        await self.banco.executar(operacao)
        return antiga

    @staticmethod
    def habilidades_de(ficha: dict) -> dict:
        """{'forca': 3, ...} a partir de uma linha da tabela fichas."""
        return {h: ficha[h] for h in HABILIDADES}
