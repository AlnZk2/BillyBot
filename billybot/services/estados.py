"""
estados.py - Humor e emoções do jogador (base da versão 2.2.0).

Cada jogador tem variáveis como medo, confiança e contaminação fúngica, definidas em
data/estados.json. Nesta versão elas são criadas junto com a ficha, aparecem no /sheet
e já chegam à conversa no Contexto (contexto.estado). A 2.2.0 vai usá-las nas condições
`se` e vai alterá-las durante as conversas.
"""

from billybot.services.banco import Banco


class VariavelDesconhecida(KeyError):
    """A variável não existe em data/estados.json."""


class Estados:
    def __init__(self, banco: Banco):
        self.banco = banco

    async def obter(self, discord_id: int) -> dict:
        linhas = await self.banco.consultar(
            "SELECT variavel, valor FROM estados WHERE discord_id = ? ORDER BY variavel", (discord_id,)
        )
        return {linha["variavel"]: linha["valor"] for linha in linhas}

    async def garantir(self, discord_id: int, definicoes: dict) -> dict:
        """Cria, com o valor inicial, as variáveis que o jogador ainda não tem."""
        def operacao(conexao):
            for variavel, d in definicoes.items():
                conexao.execute(
                    "INSERT OR IGNORE INTO estados (discord_id, variavel, valor) VALUES (?, ?, ?)",
                    (discord_id, variavel, d["inicial"]),
                )
        await self.banco.executar(operacao)
        return await self.obter(discord_id)

    async def definir(self, discord_id: int, variavel: str, valor: int, definicoes: dict) -> int:
        """Define o valor (sempre entre o mínimo e o máximo da variável)."""
        if variavel not in definicoes:
            raise VariavelDesconhecida(variavel)
        d = definicoes[variavel]
        valor = max(d["minimo"], min(d["maximo"], valor))
        await self.banco.executar(lambda c: c.execute(
            "INSERT INTO estados (discord_id, variavel, valor) VALUES (?, ?, ?) "
            "ON CONFLICT(discord_id, variavel) DO UPDATE SET valor = excluded.valor",
            (discord_id, variavel, valor),
        ))
        return valor

    async def ajustar(self, discord_id: int, variavel: str, delta: int, definicoes: dict) -> int:
        """Soma (ou subtrai) do valor atual, respeitando os limites."""
        if variavel not in definicoes:
            raise VariavelDesconhecida(variavel)
        atual = (await self.obter(discord_id)).get(variavel, definicoes[variavel]["inicial"])
        return await self.definir(discord_id, variavel, atual + delta, definicoes)
