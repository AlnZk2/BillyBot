import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from helpers import JOGADOR, bot_pronto, ctx_falso, embed_enviado


def test_marca_e_desmarca(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Memoria")
        ctx, _ = ctx_falso()

        await cog.marca.callback(cog, ctx, JOGADOR, "Roubou_Relogio")  # maiúsculas viram minúsculas
        assert "Marca adicionada" in embed_enviado(ctx).title
        await cog.marca.callback(cog, ctx, JOGADOR, "roubou_relogio")
        assert "Já tinha a marca" in embed_enviado(ctx).title
        await cog.marca.callback(cog, ctx, JOGADOR, "com espaço")
        assert "Marca inválida" in embed_enviado(ctx).title
        assert [m["marca"] for m in await bot.memoria.marcas(1)] == ["roubou_relogio"]

        await cog.desmarcar.callback(cog, ctx, JOGADOR, "roubou_relogio")
        assert "Marca removida" in embed_enviado(ctx).title
        await cog.desmarcar.callback(cog, ctx, JOGADOR, "roubou_relogio")
        assert "Marca não encontrada" in embed_enviado(ctx).title
    asyncio.run(main())


def test_memoria_mostra_historico_e_marcas(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Memoria")
        ctx, _ = ctx_falso()
        await cog.memoria.callback(cog, ctx, JOGADOR)
        assert "Nenhuma conversa registrada" in embed_enviado(ctx).fields[0].value

        execucao = await bot.memoria.iniciar_execucao(1, "prologo")
        await bot.memoria.registrar(execucao, 1, "prologo", [("visita", "despertar"), ("marca", "m", "despertar")])
        await bot.memoria.finalizar_execucao(execucao, "fim_prologo", "terminou")
        await cog.memoria.callback(cog, ctx, JOGADOR)
        campos = {c.name: c.value for c in embed_enviado(ctx).fields}
        assert "`prologo`: 1 vez(es), 1 carta(s) vista(s), último final: fim_prologo" in campos["Conversas"]
        assert "`m`" in campos["Marcas"]
    asyncio.run(main())


def test_esquecer_pede_confirmacao_antes_de_apagar(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Memoria")
        ctx, _ = ctx_falso()
        await bot.memoria.adicionar_marca(1, "x")

        await cog.esquecer.callback(cog, ctx, JOGADOR, None, None)
        assert "Confirme para apagar" in embed_enviado(ctx).title
        assert "todas" in embed_enviado(ctx).description
        assert len(await bot.memoria.marcas(1)) == 1  # nada foi apagado ainda

        await cog.esquecer.callback(cog, ctx, JOGADOR, "confirmar", None)  # "!esquecer @j confirmar" apaga tudo
        assert "Memória apagada" in embed_enviado(ctx).title
        assert await bot.memoria.marcas(1) == []
    asyncio.run(main())


def test_esquecer_so_uma_conversa(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Memoria")
        ctx, _ = ctx_falso()
        for conversa in ("prologo", "deuzebio"):
            execucao = await bot.memoria.iniciar_execucao(1, conversa)
            await bot.memoria.registrar(execucao, 1, conversa, [("marca", f"m_{conversa}", "a")])

        await cog.esquecer.callback(cog, ctx, JOGADOR, "Prologo", "confirmar")
        assert {m["marca"] for m in await bot.memoria.marcas(1)} == {"m_deuzebio"}
    asyncio.run(main())


def test_sincronizar_comandos_slash(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Admin")
        ctx, _ = ctx_falso()
        bot.tree.sync = AsyncMock(return_value=[SimpleNamespace(name="sheet")])
        await cog.sincronizar.callback(cog, ctx)
        embed = embed_enviado(ctx)
        assert "sincronizados" in embed.title and "/sheet" in embed.description
        assert "globalmente" in embed.description  # sem GUILD_ID

        bot.tree.sync = AsyncMock(side_effect=discord.HTTPException(SimpleNamespace(status=429, reason="limite"), "muitas"))
        await cog.sincronizar.callback(cog, ctx)
        assert "Não consegui sincronizar" in embed_enviado(ctx).title
    asyncio.run(main())


def test_com_guild_id_os_slash_sao_sincronizados_ao_ligar(settings, catalogo):
    import dataclasses

    from billybot.bot import BillyBot

    async def main():
        bot = BillyBot(dataclasses.replace(settings, guild_id=123), catalogo)
        bot.tree.sync = AsyncMock(return_value=[SimpleNamespace(name="sheet")])
        await bot.setup_hook()
        assert bot.tree.sync.await_args.kwargs["guild"].id == 123  # direto no servidor: aparece na hora

        comandos, onde = await bot.sincronizar_slash()
        assert len(comandos) == 1 and "servidor" in onde
    asyncio.run(main())


def test_falha_na_sincronizacao_ao_ligar_nao_derruba_o_bot(settings, catalogo):
    import dataclasses

    from billybot.bot import BillyBot

    async def main():
        bot = BillyBot(dataclasses.replace(settings, guild_id=123), catalogo)
        bot.tree.sync = AsyncMock(side_effect=discord.HTTPException(SimpleNamespace(status=429, reason="limite"), "muitas"))
        await bot.setup_hook()  # só registra um aviso no log
        assert "ficha" in bot.all_commands  # os cogs foram carregados mesmo assim
    asyncio.run(main())
