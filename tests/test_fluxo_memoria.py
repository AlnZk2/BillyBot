"""Teste de ponta a ponta: o que o jogador faz no prólogo muda o que o Deuzébio diz depois."""

import asyncio
import dataclasses
from types import SimpleNamespace
from unittest.mock import AsyncMock

from helpers import JOGADOR, OUTRO, bot_pronto, clicar, ctx_falso, novo_jogador, rotulos


async def _publicar(bot, ctx, canal, conversa, jogador):
    await bot.get_cog("Dialogos").iniciar(ctx, conversa, jogador)
    kw = canal.send.await_args.kwargs
    return kw["embed"], kw["view"]


def test_roubar_o_relogio_grava_marca_item_e_historico(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.personagens.criar(1, "Eli Moreira")
        ctx, canal = ctx_falso()
        _, view = await _publicar(bot, ctx, canal, "prologo", JOGADOR)

        await clicar(view, "Tentar se levantar")
        await clicar(view, "Examinar as câmaras")
        assert any("relógio" in r for r in rotulos(view))
        await clicar(view, "Pegar o relógio")

        assert [m["marca"] for m in await bot.memoria.marcas(1)] == ["roubou_relogio"]
        assert await bot.personagens.inventario(1) == {"relogio_dormente": 1}

        # termina o prólogo
        for trecho in ("Afastar-se", "Seguir pelo corredor", "Seguir até o portão", "Ir até a tosse"):
            await clicar(view, trecho)
        assert view.sessao.encerrada

        execucao = (await bot.banco.consultar("SELECT * FROM execucoes"))[0]
        assert execucao["conversa"] == "prologo" and execucao["final_no"] == "fim_prologo"
        assert execucao["motivo"] == "terminou" and execucao["terminada_em"]
        visitas = [v["no"] for v in await bot.banco.consultar("SELECT no FROM visitas ORDER BY id")]
        assert visitas[0] == "despertar" and visitas[-1] == "fim_prologo" and "roubar" in visitas
        escolhas = await bot.banco.consultar("SELECT texto FROM escolhas ORDER BY id")
        assert "Pegar o relógio do homem congelado." in [e["texto"] for e in escolhas]
    asyncio.run(main())


def test_a_marca_muda_o_deuzebio_e_o_relogio_vira_opcao(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.personagens.criar(1, "Eli Moreira")
        await bot.memoria.adicionar_marca(1, "roubou_relogio")
        await bot.personagens.dar_item(1, "relogio_dormente")

        ctx, canal = ctx_falso()
        embed, view = await _publicar(bot, ctx, canal, "deuzebio", JOGADOR)
        assert "bolso" in embed.description                     # variante por causa da marca

        await clicar(view, "Calma, vovô")                       # carta 1
        await clicar(view, "Fala logo")                         # carta 2
        assert any("Mostrar o relógio" in r for r in rotulos(view))   # carta 3: opção por causa do item
        await clicar(view, "Mostrar o relógio")
        assert view.sessao.no_atual == "relogio"
        await clicar(view, "Voltar ao que o velho dizia")
        assert view.sessao.no_atual == "carta3"
        assert not any("Mostrar o relógio" in r for r in rotulos(view))  # uma_vez: sumiu
    asyncio.run(main())


def test_quem_nao_roubou_nao_ve_nada_disso(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        ctx, canal = ctx_falso()
        embed, view = await _publicar(bot, ctx, canal, "deuzebio", OUTRO)
        assert "bolso" not in embed.description
        await clicar(view, "Calma, vovô", OUTRO)
        await clicar(view, "Fala logo", OUTRO)
        assert not any("relógio" in r for r in rotulos(view))
    asyncio.run(main())


def test_finais_do_deuzebio_deixam_marca_e_entregam_a_chave(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.personagens.criar(1, "Eli")
        ctx, canal = ctx_falso()
        _, view = await _publicar(bot, ctx, canal, "deuzebio", JOGADOR)
        # só respostas pacíficas
        for trecho in ("Calma, vovô", "Sinto muito", "Só quero ajudar", "Talvez não", "Não vou te matar"):
            await clicar(view, trecho)
        assert view.sessao.no_atual == "final_pacifica"
        assert {m["marca"] for m in await bot.memoria.marcas(1)} == {"deuzebio_poupado"}
        assert await bot.personagens.inventario(1) == {"chave_escritorio": 1}
    asyncio.run(main())


def test_final_agressivo_entrega_a_chave_sem_nome(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.personagens.criar(1, "Eli")
        ctx, canal = ctx_falso()
        _, view = await _publicar(bot, ctx, canal, "deuzebio", JOGADOR)
        for trecho in ("Cala a boca", "Então é questão de tempo", "Tudo o que você tiver", "Eu me viro", "Vou revistar"):
            await clicar(view, trecho)
        assert view.sessao.no_atual == "final_agressiva"
        assert await bot.personagens.inventario(1) == {"chave_desgastada": 1}
        assert {m["marca"] for m in await bot.memoria.marcas(1)} == {"deuzebio_revistado"}
    asyncio.run(main())


def test_sem_personagem_os_itens_nao_somem_em_silencio(settings, catalogo):
    async def main():
        bot = await bot_pronto(dataclasses.replace(settings, canal_rpg_id=9), catalogo)
        rpg = SimpleNamespace(id=9, send=AsyncMock(return_value=SimpleNamespace()), mention="#rpg")
        bot.get_channel = lambda canal_id: rpg if canal_id == 9 else None
        ctx, comandos = ctx_falso(canal_id=5)

        await bot.get_cog("Dialogos").iniciar(ctx, "prologo", JOGADOR)   # o jogador não tem personagem
        view = rpg.send.await_args.kwargs["view"]
        await clicar(view, "Tentar se levantar")
        await clicar(view, "Procurar seus pertences")

        avisos = [c.args[0] for c in comandos.send.await_args_list if c.args]
        assert any("ainda não tem personagem" in a and "mochila x1" in a for a in avisos)
        assert await bot.personagens.inventario(1) == {}
        # mas a memória (marcas e visitas) continua sendo gravada
        assert len(await bot.banco.consultar("SELECT * FROM visitas")) >= 3
    asyncio.run(main())


def test_conversa_sem_jogador_marcado_nao_grava_nada(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        ctx, canal = ctx_falso()
        _, view = await _publicar(bot, ctx, canal, "prologo", None)
        await clicar(view, "Tentar se levantar", usuario=novo_jogador(77, "Qualquer um"))
        assert await bot.banco.consultar("SELECT * FROM execucoes") == []
        assert await bot.banco.consultar("SELECT * FROM visitas") == []
    asyncio.run(main())


def test_conversa_que_expira_e_registrada_como_expirada(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        ctx, canal = ctx_falso()
        _, view = await _publicar(bot, ctx, canal, "prologo", JOGADOR)
        view.mensagem = SimpleNamespace(edit=AsyncMock())
        await view.on_timeout()
        execucao = (await bot.banco.consultar("SELECT * FROM execucoes"))[0]
        assert execucao["motivo"] == "expirou" and execucao["final_no"] == "despertar"
    asyncio.run(main())


def test_falha_no_banco_nao_derruba_a_conversa(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        ctx, canal = ctx_falso()
        _, view = await _publicar(bot, ctx, canal, "prologo", JOGADOR)
        bot.memoria.registrar = AsyncMock(side_effect=RuntimeError("disco cheio"))
        await clicar(view, "Tentar se levantar")  # não pode estourar
        assert view.sessao.no_atual == "levantar"
    asyncio.run(main())
