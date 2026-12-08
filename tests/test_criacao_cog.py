"""Painel do mestre (liberar, fechar, refazer) e o cargo de ESPECTADOR."""

import asyncio
import dataclasses
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from billybot.bot import BillyBot
from billybot.ui.criacao import PainelCriacaoView
from helpers import (
    DADOS_OK, HABILIDADES_OK, CargoFalso, MembroFalso, ServidorFalso, bot_pronto, ctx_falso,
    embed_enviado, erro_http,
)

DADOS_BANCO = {
    "nome": "STEFANO SERO", "idade": 30, "trabalho": "Mecânico", "historia": "x" * 30, "experiencias": "y" * 15,
    "vicios": None, "cabelo": "Castanho", "caracteristicas_faciais": "Barba", "caracteristicas_corporais": "Alto",
    "vestimenta": "Jaqueta", "acessorios": None, "tatuagens": None, "referencias": None,
}


async def bot_com_canais(settings, catalogo, criacao=True, fichas=True, **extra):
    s = dataclasses.replace(settings, canal_criacao_id=10, canal_fichas_id=20, **extra)
    bot = BillyBot(s, catalogo)
    bot.tree.sync = AsyncMock(return_value=[])  # com guild_id o bot sincroniza os slash ao ligar (sem login aqui)
    await bot.setup_hook()
    bot.mensagens_do_painel = []

    async def publicar(**kw):
        mensagem = SimpleNamespace(id=555 + len(bot.mensagens_do_painel), delete=AsyncMock())
        bot.mensagens_do_painel.append(mensagem)
        return mensagem

    canal_criacao = SimpleNamespace(id=10, mention="#criacao", send=AsyncMock(side_effect=publicar))
    canal_criacao.fetch_message = AsyncMock(side_effect=lambda mid: next(m for m in bot.mensagens_do_painel if m.id == mid))
    canal_fichas = SimpleNamespace(id=20, mention="#fichas", send=AsyncMock(return_value=SimpleNamespace(id=777)))
    canais = {10: canal_criacao if criacao else None, 20: canal_fichas if fichas else None}
    bot.get_channel = lambda cid: canais.get(cid)
    return bot, canal_criacao


# ====================================================================== liberar / fechar
def test_liberar_publica_o_painel_com_o_texto_e_o_botao(settings, catalogo):
    async def main():
        bot, canal = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        await cog.liberar_criacao.callback(cog, ctx)

        kw = canal.send.await_args.kwargs
        assert "CRIAÇÃO DA FICHA DO PERSONAGEM" in kw["embed"].title
        assert "Deverá ser humano" in kw["embed"].description
        assert isinstance(kw["view"], PainelCriacaoView) and kw["view"].children[0].label == "Crie seu personagem"
        assert await bot.banco.config_obter("painel_criacao") == "10:555"
        assert "Criação liberada" in embed_enviado(ctx).title and "<#20>" in embed_enviado(ctx).description
    asyncio.run(main())


def test_so_existe_um_painel_por_vez(settings, catalogo):
    async def main():
        bot, canal = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        await cog.liberar_criacao.callback(cog, ctx)
        await cog.liberar_criacao.callback(cog, ctx)
        primeira, segunda = bot.mensagens_do_painel
        primeira.delete.assert_awaited_once()      # o painel antigo foi removido
        segunda.delete.assert_not_awaited()
        assert await bot.banco.config_obter("painel_criacao") == f"10:{segunda.id}"
    asyncio.run(main())


def test_liberar_exige_os_dois_canais_configurados(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo, criacao=False)
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        await cog.liberar_criacao.callback(cog, ctx)
        assert "Canal de criação não encontrado" in embed_enviado(ctx).title

        bot, canal = await bot_com_canais(settings, catalogo, fichas=False)
        cog = bot.get_cog("Criacao")
        await cog.liberar_criacao.callback(cog, ctx)
        assert "Canal de fichas não encontrado" in embed_enviado(ctx).title
        canal.send.assert_not_awaited()  # sem para onde mandar as fichas, nem publica o painel

        sem_nada = await bot_pronto(settings, catalogo)  # os dois IDs em 0
        await sem_nada.get_cog("Criacao").liberar_criacao.callback(sem_nada.get_cog("Criacao"), ctx)
        assert "CANAL_CRIACAO_ID" in embed_enviado(ctx).description
    asyncio.run(main())


def test_liberar_sem_permissao_no_canal(settings, catalogo):
    async def main():
        bot, canal = await bot_com_canais(settings, catalogo)
        canal.send = AsyncMock(side_effect=erro_http())
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        await cog.liberar_criacao.callback(cog, ctx)
        assert "Sem permissão" in embed_enviado(ctx).title
        assert await bot.banco.config_obter("painel_criacao") is None
    asyncio.run(main())


def test_fechar_remove_o_painel(settings, catalogo):
    async def main():
        bot, canal = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        await cog.fechar_criacao.callback(cog, ctx)
        assert "Nada para fechar" in embed_enviado(ctx).title

        await cog.liberar_criacao.callback(cog, ctx)
        await cog.fechar_criacao.callback(cog, ctx)
        bot.mensagens_do_painel[0].delete.assert_awaited_once()
        assert "Criação fechada" in embed_enviado(ctx).title
        assert await bot.banco.config_obter("painel_criacao") is None
    asyncio.run(main())


def test_fechar_funciona_mesmo_se_o_painel_ja_foi_apagado_a_mao(settings, catalogo):
    async def main():
        bot, canal = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        await cog.liberar_criacao.callback(cog, ctx)
        canal.fetch_message = AsyncMock(side_effect=erro_http(discord.NotFound, "Unknown Message"))
        await cog.fechar_criacao.callback(cog, ctx)
        assert "Criação fechada" in embed_enviado(ctx).title
        assert await bot.banco.config_obter("painel_criacao") is None
    asyncio.run(main())


# ====================================================================== refazer
def test_refazer_pede_confirmacao_e_depois_desfaz_tudo(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        cargo = CargoFalso("STEFANO SERO")
        guild = ServidorFalso(cargos=[cargo])
        membro = MembroFalso(1, "Alan", guild, [cargo])
        membro.nick = "STEFANO SERO"
        await cog.refazer.callback(cog, ctx, membro)
        assert "Sem ficha" in embed_enviado(ctx).title

        await bot.fichas.salvar(1, DADOS_BANCO, HABILIDADES_OK, {"medo": 0})
        await bot.fichas.definir_cargo(1, cargo.id)
        await bot.personagens.dar_item(1, "stimpak", 2)

        await cog.refazer.callback(cog, ctx, membro)  # sem "confirmar": só avisa
        assert "Confirme para refazer" in embed_enviado(ctx).title and await bot.fichas.obter(1)

        await cog.refazer.callback(cog, ctx, membro, "confirmar")
        assert "Ficha apagada" in embed_enviado(ctx).title
        assert await bot.fichas.obter(1) is None and await bot.estados.obter(1) == {}
        assert cargo.apagado and membro.nick is None
        assert any(c.name == "ESPECTADOR" for c in membro.roles)  # volta a ser espectador
        assert await bot.personagens.inventario(1) == {"stimpak": 2}  # o jogo continua
    asyncio.run(main())


def test_refazer_avisa_quando_o_discord_recusa(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        ctx, _ = ctx_falso()
        guild = ServidorFalso()
        membro = MembroFalso(1, "Alan", guild)
        membro.falhas["edit"] = erro_http()
        await bot.fichas.salvar(1, DADOS_BANCO, HABILIDADES_OK)
        await cog.refazer.callback(cog, ctx, membro, "confirmar")
        embed = embed_enviado(ctx)
        assert "Ficha apagada" in embed.title and "apelido" in embed.fields[0].value
        assert await bot.fichas.obter(1) is None  # a ficha sai do banco mesmo assim
    asyncio.run(main())


# ====================================================================== cargo ESPECTADOR
def test_quem_entra_no_servidor_vira_espectador(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        guild = ServidorFalso()
        novo = MembroFalso(5, "Novato", guild)
        await cog.on_member_join(novo)
        assert [c.name for c in novo.roles] == ["ESPECTADOR"]
        outro = MembroFalso(6, "Outro", guild)
        await cog.on_member_join(outro)
        assert len([c for c in guild.roles if c.name == "ESPECTADOR"]) == 1  # o cargo é criado só uma vez
    asyncio.run(main())


def test_bots_e_outros_servidores_sao_ignorados(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo, guild_id=5)
        cog = bot.get_cog("Criacao")
        robo = MembroFalso(7, "Robô", ServidorFalso(guild_id=5), bot=True)
        await cog.on_member_join(robo)
        assert robo.roles == []
        de_fora = MembroFalso(8, "Visitante", ServidorFalso(guild_id=99))
        await cog.on_member_join(de_fora)
        assert de_fora.roles == []
        do_rpg = MembroFalso(9, "Jogador", ServidorFalso(guild_id=5))
        await cog.on_member_join(do_rpg)
        assert [c.name for c in do_rpg.roles] == ["ESPECTADOR"]
    asyncio.run(main())


def test_o_nome_do_cargo_de_entrada_vem_do_env(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo, cargo_espectador="VISITANTE")
        novo = MembroFalso(5, "Novato", ServidorFalso())
        await bot.get_cog("Criacao").on_member_join(novo)
        assert [c.name for c in novo.roles] == ["VISITANTE"]
    asyncio.run(main())


def test_espectador_sai_quando_o_mestre_da_outro_cargo(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        espectador = CargoFalso("ESPECTADOR")
        guild = ServidorFalso(cargos=[espectador])
        antes = MembroFalso(5, "Alan", guild, [espectador])
        depois = MembroFalso(5, "Alan", guild, [espectador, CargoFalso("SOBREVIVENTE")])
        await cog.on_member_update(antes, depois)
        assert [c.name for c in depois.roles] == ["SOBREVIVENTE"]
    asyncio.run(main())


def test_espectador_fica_quando_nao_ganhou_outro_cargo(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo)
        cog = bot.get_cog("Criacao")
        espectador = CargoFalso("ESPECTADOR")
        guild = ServidorFalso(cargos=[espectador])

        # ganhou só o próprio ESPECTADOR (é o que acontece na entrada)
        antes = MembroFalso(5, "Alan", guild, [])
        depois = MembroFalso(5, "Alan", guild, [espectador])
        await cog.on_member_update(antes, depois)
        assert depois.roles == [espectador]

        # cargo gerenciado (de bot ou integração) não conta
        gerenciado = CargoFalso("Integração", gerenciado=True)
        antes = MembroFalso(5, "Alan", guild, [espectador])
        depois = MembroFalso(5, "Alan", guild, [espectador, gerenciado])
        await cog.on_member_update(antes, depois)
        assert espectador in depois.roles

        # perder um cargo não tira o ESPECTADOR
        outro = CargoFalso("OUTRO")
        antes = MembroFalso(5, "Alan", guild, [espectador, outro])
        depois = MembroFalso(5, "Alan", guild, [espectador])
        await cog.on_member_update(antes, depois)
        assert depois.roles == [espectador]

        # bots são ignorados
        antes = MembroFalso(6, "Robô", guild, [espectador], bot=True)
        depois = MembroFalso(6, "Robô", guild, [espectador, outro], bot=True)
        await cog.on_member_update(antes, depois)
        assert espectador in depois.roles
    asyncio.run(main())


def test_falha_ao_tirar_o_espectador_nao_derruba_o_evento(settings, catalogo):
    async def main():
        bot, _ = await bot_com_canais(settings, catalogo)
        espectador = CargoFalso("ESPECTADOR")
        guild = ServidorFalso(cargos=[espectador])
        antes = MembroFalso(5, "Alan", guild, [espectador])
        depois = MembroFalso(5, "Alan", guild, [espectador, CargoFalso("X")])
        depois.falhas["remove_roles"] = erro_http()
        await bot.get_cog("Criacao").on_member_update(antes, depois)  # só registra no log
        assert espectador in depois.roles
    asyncio.run(main())


def test_intents_de_membros_esta_ligada(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        assert bot.intents.members and bot.intents.message_content
    asyncio.run(main())
