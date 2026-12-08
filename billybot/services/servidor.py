"""
servidor.py - O que a ficha faz no servidor do Discord: cargo, apelido e cargo de espectador.

Funções pequenas que NUNCA estouram erro por falta de permissão: elas devolvem avisos,
para a ficha ser salva mesmo se o bot não puder mexer em cargos ou apelidos.
"""

import logging
from dataclasses import dataclass, field

import discord

log = logging.getLogger("billybot.servidor")

COR_ESPECTADOR = 0x95A5A6  # cinza, só usada se o cargo ESPECTADOR ainda não existir

AVISO_CARGOS = (
    "Não consegui criar ou dar o cargo. Confira se o bot tem a permissão **Gerenciar Cargos** "
    "e se o cargo do bot está acima dos outros cargos."
)
AVISO_APELIDO = (
    "Não consegui mudar o apelido. O Discord não deixa o bot renomear o dono do servidor "
    "ou quem tem um cargo acima do cargo do bot (e o bot precisa de **Gerenciar Apelidos**)."
)


@dataclass
class ResultadoServidor:
    cargo: object = None
    apelido_alterado: bool = False
    avisos: list = field(default_factory=list)


def achar_cargo(guild, nome: str):
    return discord.utils.get(guild.roles, name=nome)


async def aplicar_ficha(guild, membro, nome: str, cor: int, nome_espectador: str) -> ResultadoServidor:
    """Cria o cargo NOME SOBRENOME (com a cor), dá ao jogador, tira o ESPECTADOR e muda o apelido."""
    resultado = ResultadoServidor()

    try:
        cargo = await guild.create_role(
            name=nome, colour=discord.Colour(cor), reason="Ficha de personagem criada pelo BillyBot"
        )
        await membro.add_roles(cargo, reason="Ficha de personagem criada pelo BillyBot")
        resultado.cargo = cargo
    except discord.Forbidden:
        resultado.avisos.append(AVISO_CARGOS)
    except discord.HTTPException as erro:
        resultado.avisos.append(f"O Discord recusou o cargo: {erro}")

    espectador = achar_cargo(guild, nome_espectador)
    if espectador is not None and espectador in membro.roles:
        try:
            await membro.remove_roles(espectador, reason="O jogador criou a ficha")
        except discord.HTTPException:
            resultado.avisos.append(f"Não consegui tirar o cargo {nome_espectador}.")

    try:
        await membro.edit(nick=nome, reason="Nome do personagem")
        resultado.apelido_alterado = True
    except discord.Forbidden:
        resultado.avisos.append(AVISO_APELIDO)
    except discord.HTTPException as erro:
        resultado.avisos.append(f"O Discord recusou o apelido: {erro}")
    return resultado


async def dar_espectador(membro, nome_cargo: str):
    """Dá o cargo ESPECTADOR (cria o cargo, cinza e sem permissões, se não existir)."""
    guild = membro.guild
    cargo = achar_cargo(guild, nome_cargo)
    try:
        if cargo is None:
            cargo = await guild.create_role(
                name=nome_cargo, colour=discord.Colour(COR_ESPECTADOR), reason="Cargo de espectador do BillyBot"
            )
        await membro.add_roles(cargo, reason="Novo membro do servidor do RPG")
        return cargo
    except discord.HTTPException as erro:
        log.warning("Não consegui dar o cargo %s a %s: %s", nome_cargo, membro, erro)
        return None


async def desfazer_ficha(guild, membro, cargo_id, nome_espectador: str) -> list:
    """Apaga o cargo do personagem, limpa o apelido e devolve o cargo de espectador."""
    avisos = []
    cargo = guild.get_role(cargo_id) if cargo_id else None
    if cargo is not None:
        try:
            await cargo.delete(reason="Ficha refeita pelo mestre")
        except discord.HTTPException:
            avisos.append("Não consegui apagar o cargo do personagem.")
    try:
        await membro.edit(nick=None, reason="Ficha refeita pelo mestre")
    except discord.HTTPException:
        avisos.append("Não consegui limpar o apelido.")
    if await dar_espectador(membro, nome_espectador) is None:
        avisos.append(f"Não consegui devolver o cargo {nome_espectador}.")
    return avisos
