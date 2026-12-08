import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from helpers import JOGADOR, OUTRO, bot_pronto, ctx_falso, embed_enviado


def _campos(embed):
    return {c.name: c.value for c in embed.fields}


def _interacao_slash(usuario=JOGADOR):
    return SimpleNamespace(user=usuario, response=SimpleNamespace(send_message=AsyncMock()))


def test_sheet_sem_personagem_responde_so_para_o_jogador(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        interacao = _interacao_slash()
        await cog.sheet.callback(cog, interacao)
        kw = interacao.response.send_message.await_args.kwargs
        assert kw["ephemeral"] is True and "ainda não tem personagem" in kw["embed"].title
    asyncio.run(main())


def test_sheet_mostra_ficha_e_inventario_so_para_o_dono(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        await bot.personagens.criar(1, "Eli Moreira")
        await bot.personagens.ajustar_saude(1, "-", 40)
        await bot.personagens.dar_itens(1, {"sucata_metal": 3, "stimpak": 1})

        interacao = _interacao_slash()
        await cog.sheet.callback(cog, interacao)
        kw = interacao.response.send_message.await_args.kwargs
        assert kw["ephemeral"] is True
        campos = _campos(kw["embed"])
        assert "60/100" in campos["Saúde"] and "Sucata de metal ×3" in campos["Inventário"]
        assert "Escolhas marcantes" not in campos  # marcas são só do mestre

        # outro jogador não vê a ficha do primeiro
        outra = _interacao_slash(OUTRO)
        await cog.sheet.callback(cog, outra)
        assert "ainda não tem personagem" in outra.response.send_message.await_args.kwargs["embed"].title
    asyncio.run(main())


def test_mestre_cria_e_ajusta_o_personagem(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()

        await cog.personagem.callback(cog, ctx, JOGADOR, nome="Eli Moreira")
        assert "Personagem salvo" in embed_enviado(ctx).title
        assert (await bot.personagens.obter(1))["personagem"] == "Eli Moreira"

        await cog.personagem.callback(cog, ctx, JOGADOR, nome="x" * 61)
        assert "Nome muito grande" in embed_enviado(ctx).title

        for valor, esperado in (("-30", 70), ("+10", 80), ("=55", 55), ("+999", 100)):
            await cog.saude.callback(cog, ctx, JOGADOR, valor)
            assert f"{esperado}/100" in embed_enviado(ctx).description
        await cog.saude.callback(cog, ctx, JOGADOR, "muita")
        assert "Valor inválido" in embed_enviado(ctx).title

        await cog.status.callback(cog, ctx, JOGADOR, texto="Contaminado")
        await cog.local.callback(cog, ctx, JOGADOR, texto="Corredor leste")
        dados = await bot.personagens.obter(1)
        assert dados["status"] == "Contaminado" and dados["local"] == "Corredor leste"
        await cog.status.callback(cog, ctx, JOGADOR, texto="x" * 101)
        assert "Texto muito grande" in embed_enviado(ctx).title
    asyncio.run(main())


def test_mestre_da_e_tira_itens(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()
        await bot.personagens.criar(1, "Eli")

        await cog.dar.callback(cog, ctx, JOGADOR, "Stimpak", 2)  # maiúsculas são aceitas
        assert "Item entregue" in embed_enviado(ctx).title and "agora tem 2" in embed_enviado(ctx).description
        await cog.dar.callback(cog, ctx, JOGADOR, "item_fantasma", 1)
        assert "Item desconhecido" in embed_enviado(ctx).title
        await cog.dar.callback(cog, ctx, JOGADOR, "stimpak", 0)
        assert "Quantidade inválida" in embed_enviado(ctx).title

        await cog.tirar.callback(cog, ctx, JOGADOR, "stimpak", 1)
        assert "sobraram 1" in embed_enviado(ctx).description
        await cog.tirar.callback(cog, ctx, JOGADOR, "stimpak", 5)
        assert "Não tem o suficiente" in embed_enviado(ctx).title
        assert await bot.personagens.inventario(1) == {"stimpak": 1}
    asyncio.run(main())


def test_comandos_avisam_quando_o_jogador_nao_tem_personagem(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()
        chamadas = [
            cog.ficha.callback(cog, ctx, JOGADOR),
            cog.saude.callback(cog, ctx, JOGADOR, "+5"),
            cog.status.callback(cog, ctx, JOGADOR, texto="x"),
            cog.local.callback(cog, ctx, JOGADOR, texto="x"),
            cog.dar.callback(cog, ctx, JOGADOR, "stimpak", 1),
            cog.tirar.callback(cog, ctx, JOGADOR, "stimpak", 1),
        ]
        for chamada in chamadas:
            await chamada
            assert "Sem personagem" in embed_enviado(ctx).title
    asyncio.run(main())


def test_ficha_do_mestre_mostra_as_marcas(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()
        await bot.personagens.criar(1, "Eli")
        await bot.memoria.adicionar_marca(1, "roubou_relogio")
        await cog.ficha.callback(cog, ctx, JOGADOR)
        assert "`roubou_relogio`" in _campos(embed_enviado(ctx))["Escolhas marcantes"]
    asyncio.run(main())


def test_comando_itens_lista_o_catalogo(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()
        await cog.itens.callback(cog, ctx)
        descricao = embed_enviado(ctx).description
        assert all(f"`{item_id}`" in descricao for item_id in catalogo.itens)
    asyncio.run(main())
