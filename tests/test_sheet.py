"""O /sheet com as páginas da ficha completa: resumo, história, visual e histórico."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from billybot.ui.sheet import SheetView
from helpers import JOGADOR, OUTRO, bot_pronto, ctx_falso, embed_enviado, interacao

DADOS = {
    "nome": "STEFANO SERO", "idade": 30, "trabalho": "Mecânico", "historia": "Nasci no sul e corri para o abrigo.",
    "experiencias": "Consertei geradores.", "vicios": None, "cabelo": "Castanho curto",
    "caracteristicas_faciais": "Barba", "caracteristicas_corporais": "Alto e magro", "vestimenta": "Jaqueta preta",
    "acessorios": None, "tatuagens": "Âncora", "referencias": None,
}
HAB = {"forca": 5, "percepcao": 3, "resistencia": 3, "carisma": 4, "inteligencia": 2, "agilidade": 2, "sorte": 2}
ESTADOS = {"medo": 10, "confianca": 50, "contaminacao_fungica": 0}


def _slash():
    return SimpleNamespace(user=JOGADOR, response=SimpleNamespace(send_message=AsyncMock()))


def test_sheet_de_quem_criou_a_ficha_tem_quatro_paginas(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.fichas.salvar(1, DADOS, HAB, ESTADOS)
        await bot.personagens.dar_item(1, "stimpak", 2)
        cog = bot.get_cog("Ficha")
        inter = _slash()
        await cog.sheet.callback(cog, inter)

        kw = inter.response.send_message.await_args.kwargs
        assert kw["ephemeral"] is True and isinstance(kw["view"], SheetView)
        assert list(kw["view"].paginas) == ["Resumo", "História", "Visual", "Histórico"]

        campos = {c.name: c.value for c in kw["embed"].fields}
        assert "**Força** `▰▰▰▰▰▱▱▱▱▱` **5**" in campos["Habilidades"]            # novidades da ficha 2.1.1
        assert "Medo" in campos["Humor e emoções"] and "Confiança" in campos["Humor e emoções"]  # base da 2.2.0
        assert "💉 Stimpak ×2" in campos["Inventário"] and "100/100" in campos["Saúde"]        # itens 3 e 4 (2.1.0)
        assert "Escolhas marcantes" not in campos                                              # marcas: só o mestre vê
    asyncio.run(main())


def test_as_paginas_trocam_com_os_botoes(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.fichas.salvar(1, DADOS, HAB, ESTADOS)
        cog = bot.get_cog("Ficha")
        inter = _slash()
        await cog.sheet.callback(cog, inter)
        view = inter.response.send_message.await_args.kwargs["view"]

        botoes = {b.label: b for b in view.children}
        assert botoes["Resumo"].disabled and not botoes["História"].disabled  # a página aberta fica desabilitada

        clique = interacao(JOGADOR)
        await botoes["História"].callback(clique)
        embed = clique.response.edit_message.await_args.kwargs["embed"]
        assert embed.title == "📖 História de STEFANO SERO" and embed.description == DADOS["historia"]
        campos = {c.name: c.value for c in embed.fields}
        assert campos["Idade"] == "30" and campos["Vícios"] == "*Nulo*"
        assert {b.label: b for b in view.children}["História"].disabled

        await {b.label: b for b in view.children}["Visual"].callback(clique)
        visual = {c.name: c.value for c in clique.response.edit_message.await_args.kwargs["embed"].fields}
        assert visual["Tatuagens"] == "Âncora" and visual["Acessórios"] == "*Nulo*"
    asyncio.run(main())


def test_so_o_dono_troca_de_pagina(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.fichas.salvar(1, DADOS, HAB, ESTADOS)
        cog = bot.get_cog("Ficha")
        inter = _slash()
        await cog.sheet.callback(cog, inter)
        view = inter.response.send_message.await_args.kwargs["view"]
        intruso = interacao(OUTRO)
        assert await view.interaction_check(intruso) is False
        assert "não é sua" in intruso.response.send_message.await_args.args[0]
        assert await view.interaction_check(interacao(JOGADOR)) is True
    asyncio.run(main())


def test_personagem_criado_pelo_mestre_nao_tem_historia_nem_visual(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()
        await cog.personagem.callback(cog, ctx, JOGADOR, nome="Eli Moreira")
        inter = _slash()
        await cog.sheet.callback(cog, inter)
        kw = inter.response.send_message.await_args.kwargs
        assert "Habilidades" not in {c.name for c in kw["embed"].fields}
        assert kw["view"].paginas["História"].title == "ℹ️ Sem ficha de criação"
        # o !personagem já cria o humor e as emoções iniciais (ambiente da 2.2.0)
        assert await bot.estados.obter(1) == {"confianca": 50, "contaminacao_fungica": 0, "medo": 0}
        assert "Humor e emoções" in {c.name for c in kw["embed"].fields}
    asyncio.run(main())


def test_pagina_historico_lista_as_conversas(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.fichas.salvar(1, DADOS, HAB, ESTADOS)
        execucao = await bot.memoria.iniciar_execucao(1, "prologo")
        await bot.memoria.registrar(execucao, 1, "prologo", [("visita", "despertar"), ("visita", "levantar")])
        cog = bot.get_cog("Ficha")
        inter = _slash()
        await cog.sheet.callback(cog, inter)
        historico = inter.response.send_message.await_args.kwargs["view"].paginas["Histórico"]
        assert "`prologo`: 1 vez(es), 2 carta(s) vista(s)" in historico.description
        # o jogador sem conversas vê uma mensagem amigável
        await bot.fichas.salvar(2, {**DADOS, "nome": "OUTRO NOME"}, HAB, ESTADOS)
        vazio = bot.embeds.paginas_da_ficha(await bot.personagens.obter(2), {}, None, {}, [], None)
        assert "ainda não fez nenhuma conversa" in vazio["Histórico"].description
    asyncio.run(main())


def test_ficha_do_mestre_tem_as_paginas_e_as_marcas(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        await bot.fichas.salvar(1, DADOS, HAB, ESTADOS)
        await bot.memoria.adicionar_marca(1, "roubou_relogio")
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()
        await cog.ficha.callback(cog, ctx, JOGADOR)
        kw = ctx.send.await_args.kwargs
        assert isinstance(kw["view"], SheetView) and kw["view"].dono_id == 999  # quem usa os botões é o mestre
        campos = {c.name: c.value for c in kw["embed"].fields}
        assert "`roubou_relogio`" in campos["Escolhas marcantes"] and "Habilidades" in campos
    asyncio.run(main())


def test_ficha_do_mestre_sem_personagem_avisa(settings, catalogo):
    async def main():
        bot = await bot_pronto(settings, catalogo)
        cog = bot.get_cog("Ficha")
        ctx, _ = ctx_falso()
        await cog.ficha.callback(cog, ctx, JOGADOR)
        assert "Sem personagem" in embed_enviado(ctx).title
    asyncio.run(main())
