"""O passo a passo da criação de personagem, do clique no painel até a ficha no canal do mestre."""

import asyncio
import dataclasses
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from billybot.core.ficha_regras import ErroDeFicha, classificar_cor
from billybot.ui.criacao import CriacaoView, PainelCriacaoView, validar_campo
from helpers import (
    DADOS_OK, HABILIDADES_OK, VISUAL_OK, CargoFalso, MembroFalso, ServidorFalso, botao_por_texto,
    bot_pronto, dar_pontos, erro_http, interacao_com_servidor, preencher_modal, preencher_tudo,
)


async def bot_de_criacao(settings, catalogo, fichas_ok=True):
    s = dataclasses.replace(settings, canal_fichas_id=20, canal_criacao_id=10)
    bot = await bot_pronto(s, catalogo)
    canal_fichas = SimpleNamespace(id=20, send=AsyncMock(return_value=SimpleNamespace(id=777)), mention="#fichas")
    bot.get_channel = lambda cid: canal_fichas if (cid == 20 and fichas_ok) else None
    return bot, canal_fichas


def _jogador(discord_id=1, espectador=True):
    cargo = CargoFalso("ESPECTADOR")
    guild = ServidorFalso(cargos=[cargo])
    membro = MembroFalso(discord_id, "Alan", guild, [cargo] if espectador else [])
    return guild, membro


def _regras(catalogo):
    return catalogo.template["regras"]


def _campo(catalogo, etapa, campo_id):
    return next(c for c in catalogo.template["etapas"][etapa]["campos"] if c["id"] == campo_id)


# ====================================================================== regras de cada campo
@pytest.mark.parametrize("campo_id, texto, esperado", [
    ("nome", "stefano sero", "STEFANO SERO"), ("idade", "18", 18), ("idade", "50", 50),
    ("trabalho", "Mecânico", "Mecânico"),
])
def test_campos_validos(catalogo, campo_id, texto, esperado):
    campo = _campo(catalogo, "dados", campo_id)
    assert validar_campo(campo, texto, _regras(catalogo)) == esperado


@pytest.mark.parametrize("campo_id, texto, trecho", [
    ("nome", "Stefano", "nome e sobrenome"), ("idade", "17", "entre 18 e 50"), ("idade", "51", "entre 18 e 50"),
    ("historia", "curta", "pelo menos 20"), ("trabalho", "", "obrigatório"),
])
def test_campos_invalidos(catalogo, campo_id, texto, trecho):
    campo = _campo(catalogo, "dados", campo_id)
    with pytest.raises(ErroDeFicha, match=trecho):
        validar_campo(campo, texto, _regras(catalogo))


def test_visual_nao_aceita_armas_nem_mascara_de_gas(catalogo):
    campo = _campo(catalogo, "visual", "vestimenta")
    with pytest.raises(ErroDeFicha, match="armas"):
        validar_campo(campo, "Jaqueta preta e uma pistola no cinto", _regras(catalogo))
    with pytest.raises(ErroDeFicha, match="máscara de gás"):
        validar_campo(campo, "Jaqueta e máscara de gás no rosto", _regras(catalogo))
    assert validar_campo(campo, "Armadura de couro e capacete", _regras(catalogo))  # armadura vale
    # "Referências" não passa pelo filtro: o jogador pode citar jogos e filmes
    referencias = _campo(catalogo, "visual", "referencias")
    assert validar_campo(referencias, "Parecido com o herói de um jogo com armas", _regras(catalogo))


def test_campo_opcional_vazio_vira_nulo(catalogo):
    assert validar_campo(_campo(catalogo, "dados", "vicios"), "  ", _regras(catalogo)) is None


# ====================================================================== o painel
def test_painel_e_persistente_e_o_bot_o_registra(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        painel = PainelCriacaoView(bot)
        botao = painel.children[0]
        assert painel.timeout is None and botao.label == "Crie seu personagem" and botao.custom_id == "billybot:criar_ficha"
        assert any(isinstance(v, PainelCriacaoView) for v in bot.persistent_views)  # sobrevive a reiniciar
    asyncio.run(main())


def test_clicar_no_painel_abre_o_passo_a_passo_so_para_o_jogador(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        guild, membro = _jogador()
        inter = interacao_com_servidor(membro, guild)
        await PainelCriacaoView(bot).children[0].callback(inter)
        kw = inter.response.send_message.await_args.kwargs
        assert kw["ephemeral"] is True and isinstance(kw["view"], CriacaoView)
        assert "Passo 1 de 3" in kw["embed"].title
    asyncio.run(main())


def test_quem_ja_tem_ficha_nao_cria_outra(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        guild, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        await botao_por_texto(view, "Enviar").callback(interacao_com_servidor(membro, guild))

        inter = interacao_com_servidor(membro, guild)
        await PainelCriacaoView(bot).children[0].callback(inter)
        kw = inter.response.send_message.await_args.kwargs
        assert "já tem uma ficha" in kw["embed"].title and kw["ephemeral"] is True and "view" not in kw
    asyncio.run(main())


def test_fora_do_servidor_nao_funciona(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        inter = interacao_com_servidor(MembroFalso(1), None)
        await PainelCriacaoView(bot).children[0].callback(inter)
        assert "Só no servidor" in inter.response.send_message.await_args.kwargs["embed"].title
    asyncio.run(main())


def test_so_o_dono_mexe_no_passo_a_passo(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, dono = _jogador(1)
        view = CriacaoView(bot, dono)
        intruso = interacao_com_servidor(MembroFalso(2), None)
        assert await view.interaction_check(intruso) is False
        assert await view.interaction_check(interacao_com_servidor(dono, None)) is True
    asyncio.run(main())


# ====================================================================== passo 1: dados
def test_dados_com_erro_ficam_pendentes_e_o_aviso_diz_o_motivo(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        errados = {**DADOS_OK, "nome": "Stefano", "idade": "17"}
        inter = await preencher_modal(view, "dados", 1, errados, membro)

        assert "nome" not in view.valores and "idade" not in view.valores
        assert view.valores["trabalho"] == "Mecânico"  # o que estava certo foi guardado
        embed = inter.response.edit_message.await_args.kwargs["embed"]
        aviso = next(f.value for f in embed.fields if "Atenção" in f.name)
        assert "nome e sobrenome" in aviso and "entre 18 e 50" in aviso
        assert "⬜ **Nome do personagem (Nome e Sobrenome):** *pendente*" in embed.description
        assert botao_por_texto(view, "Continuar").disabled
    asyncio.run(main())


def test_o_formulario_volta_preenchido_com_o_que_o_jogador_digitou(settings, catalogo):
    async def main():
        from billybot.ui.criacao import CamposModal
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_modal(view, "dados", 1, {**DADOS_OK, "idade": "17"}, membro)
        assert CamposModal(view, "dados", 1).entradas["idade"].default == "17"  # não perde o texto digitado
    asyncio.run(main())


def test_continuar_so_libera_com_tudo_certo_e_a_confirmacao_de_humano(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_modal(view, "dados", 1, DADOS_OK, membro)
        assert view.etapa_completa("dados") and not view.dados_completos()
        assert botao_por_texto(view, "Continuar").disabled  # falta confirmar que é humano

        await botao_por_texto(view, "humano").callback(interacao_com_servidor(membro, None))
        assert view.dados_completos() and not botao_por_texto(view, "Continuar").disabled
        await botao_por_texto(view, "humano").callback(interacao_com_servidor(membro, None))  # desmarcar
        assert not view.dados_completos()
    asyncio.run(main())


def test_vicios_opcional_aparece_como_nulo(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        assert "➖ **Vícios (Opcional):** *nulo (opcional)*" in view.embed().description
        await preencher_modal(view, "dados", 2, {"vicios": "Café demais"}, membro)
        assert view.valores["vicios"] == "Café demais"
        await preencher_modal(view, "dados", 2, {"vicios": ""}, membro)
        assert view.valores["vicios"] is None
    asyncio.run(main())


# ====================================================================== passo 2: visual
def test_visual_recusa_arma_e_mascara_de_gas_e_aceita_o_resto(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        view.pagina = "visual"
        view._montar()
        ruim = {**VISUAL_OK, "vestimenta": "Casaco longo com uma espingarda", "acessorios": "Máscara de gás"}
        inter = await preencher_modal(view, "visual", 1, ruim, membro)
        aviso = next(f.value for f in inter.response.edit_message.await_args.kwargs["embed"].fields)
        assert "armas" in aviso and "máscara de gás" in aviso
        assert not view.etapa_completa("visual") and botao_por_texto(view, "Continuar").disabled

        await preencher_modal(view, "visual", 1, {**VISUAL_OK, "acessorios": ""}, membro)
        assert view.etapa_completa("visual") and view.valores["acessorios"] is None
        assert not botao_por_texto(view, "Continuar").disabled
    asyncio.run(main())


def test_grupo_2_do_visual_tem_tatuagens_e_referencias_opcionais(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_modal(view, "visual", 2, {"tatuagens": "Âncora no braço", "referencias": "Ordem Paranormal"}, membro)
        assert view.valores["tatuagens"] == "Âncora no braço" and view.valores["referencias"] == "Ordem Paranormal"
    asyncio.run(main())


# ====================================================================== passo 3: a tabela de habilidades
def _habilidades(catalogo):
    from billybot.ui.criacao import SelectHabilidade
    return SelectHabilidade


def test_a_tabela_mostra_o_total_e_o_alerta_conforme_os_pontos(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        view.pagina = "habilidades"
        view._montar()
        assert "0/21" in view.embed().description and "faltam **21**" in view.embed().description
        assert botao_por_texto(view, "Enviar").disabled

        await dar_pontos(view, {"forca": 5, "percepcao": 5}, membro)
        d = view.embed().description
        assert "10/21" in d and "faltam **11**" in d and "Sem valor ainda" in d
        assert "**Força** `▰▰▰▰▰▱▱▱▱▱` **5**" in d and "**Sorte** `▱▱▱▱▱▱▱▱▱▱` **—**" in d

        await dar_pontos(view, {"resistencia": 10, "carisma": 10}, membro)
        d = view.embed().description
        assert "passou **9** ponto(s)" in d and "Reduza alguma habilidade" in d
        assert botao_por_texto(view, "Enviar").disabled  # acima de 21 também bloqueia
    asyncio.run(main())


def test_enviar_so_libera_com_21_exatos_e_tudo_preenchido(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro, pontos={**HABILIDADES_OK, "sorte": 2})
        assert view.situacao().estado == "faltam" and botao_por_texto(view, "Enviar").disabled

        await dar_pontos(view, {"sorte": 3}, membro)
        assert view.situacao().pode_enviar and not botao_por_texto(view, "Enviar").disabled
        assert "21/21" in view.embed().description and "tudo certo" in view.embed().description
    asyncio.run(main())


def test_21_pontos_com_uma_habilidade_sem_valor_nao_libera(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro, pontos={"forca": 7, "percepcao": 7, "resistencia": 7})
        assert view.situacao().estado == "incompleto" and "falta preencher" in view.embed().description
        assert botao_por_texto(view, "Enviar").disabled
    asyncio.run(main())


def test_depois_de_dar_pontos_o_menu_avanca_para_a_proxima_habilidade(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        view.pagina = "habilidades"
        view._montar()
        assert view.selecionada == "forca"
        await dar_pontos(view, {"forca": 4}, membro)
        assert view.selecionada == "percepcao"
        # menu de valores tem de 1 a 10 e o primeiro menu mostra o valor atual de cada habilidade
        select_valor = next(i for i in view.children if isinstance(i, discord.ui.Select) and i.placeholder.startswith("2)"))
        assert [o.value for o in select_valor.options] == [str(n) for n in range(1, 11)]
        select_h = next(i for i in view.children if i.placeholder.startswith("1)"))
        assert select_h.options[0].label == "Força: 4" and select_h.options[1].label == "Percepção: sem valor"
        assert [o.default for o in select_h.options].count(True) == 1
    asyncio.run(main())


def test_zerar_limpa_a_tabela(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        view.pagina = "habilidades"
        view._montar()
        await dar_pontos(view, {"forca": 4, "sorte": 6}, membro)
        await botao_por_texto(view, "Zerar").callback(interacao_com_servidor(membro, None))
        assert all(v is None for v in view.habilidades.values()) and view.selecionada == "forca"
    asyncio.run(main())


def test_voltar_e_cancelar(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        _, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        assert view.pagina == "habilidades"
        await botao_por_texto(view, "Voltar").callback(interacao_com_servidor(membro, None))
        assert view.pagina == "visual" and view.valores["cabelo"]  # nada se perde ao voltar
        await botao_por_texto(view, "Voltar").callback(interacao_com_servidor(membro, None))
        assert view.pagina == "dados"
        inter = interacao_com_servidor(membro, None)
        await botao_por_texto(view, "Cancelar").callback(inter)
        assert "cancelada" in inter.response.edit_message.await_args.kwargs["embed"].title
        assert view.is_finished()
    asyncio.run(main())


# ====================================================================== enviar ao mestre
def test_envio_cria_ficha_cargo_apelido_e_manda_ao_canal_do_mestre(settings, catalogo):
    async def main():
        bot, canal_fichas = await bot_de_criacao(settings, catalogo)
        guild, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        inter = interacao_com_servidor(membro, guild)
        await botao_por_texto(view, "Enviar").callback(inter)

        # banco
        ficha = await bot.fichas.obter(1)
        assert ficha["nome"] == "STEFANO SERO" and ficha["idade"] == 30 and ficha["vicios"] is None
        assert ficha["forca"] == ficha["sorte"] == 3 and ficha["mensagem_id"] == 777
        jogo = await bot.personagens.obter(1)
        assert jogo["personagem"] == "STEFANO SERO" and jogo["saude"] == 100
        assert await bot.estados.obter(1) == {"medo": 0, "confianca": 50, "contaminacao_fungica": 0}

        # servidor
        cargo = next(c for c in guild.roles if c.name == "STEFANO SERO")
        assert ficha["cargo_id"] == cargo.id
        r, g, b = (cargo.colour.value >> 16) & 255, (cargo.colour.value >> 8) & 255, cargo.colour.value & 255
        assert classificar_cor(r, g, b) not in ("marrom", "preto", "branco", "laranja")
        assert [c.name for c in membro.roles] == ["STEFANO SERO"]  # saiu o ESPECTADOR
        assert membro.nick == "STEFANO SERO"

        # canal do mestre: duas mensagens (dados + visual, habilidades + jogo), sem avisos
        primeira, segunda = (c.kwargs for c in canal_fichas.send.await_args_list)
        assert primeira["content"] is None and "content" not in segunda
        titulos = [e.title for e in primeira["embeds"] + segunda["embeds"]]
        assert titulos == ["📋 Ficha de STEFANO SERO", "🎭 Visual do personagem", "🧪 Habilidades e humor", "🎮 Estado de jogo"]
        assert f"<@{membro.id}>" in primeira["embeds"][0].fields[0].value
        assert f"<@&{cargo.id}>" in next(f.value for f in primeira["embeds"][0].fields if f.name == "Cargo")

        # resposta ao jogador
        final = inter.edit_original_response.await_args.kwargs["embed"]
        assert "Ficha enviada ao mestre" in final.title and "STEFANO SERO" in final.description
        assert view.is_finished()
    asyncio.run(main())


def test_ficha_do_mestre_traz_dados_visual_habilidades_e_estado_de_jogo(settings, catalogo):
    async def main():
        bot, canal_fichas = await bot_de_criacao(settings, catalogo)
        guild, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        await botao_por_texto(view, "Enviar").callback(interacao_com_servidor(membro, guild))
        dados, visual = canal_fichas.send.await_args_list[0].kwargs["embeds"]
        pontos, jogo = canal_fichas.send.await_args_list[1].kwargs["embeds"]
        assert dados.description == DADOS_OK["historia"]
        campos = {f.name: f.value for f in dados.fields}
        assert campos["Idade"] == "30" and campos["Trabalho"] == "Mecânico" and campos["Vícios"] == "*Nulo*"
        campos_v = {f.name: f.value for f in visual.fields}
        assert campos_v["Cabelo"] == VISUAL_OK["cabelo"] and campos_v["Tatuagens"] == "*Nulo*"
        assert "**Total:** 21 pontos" in pontos.description and "3**" in pontos.description
        assert "Humor e emoções" in pontos.fields[0].name and "Confiança" in pontos.fields[0].value
        campos_j = {f.name: f.value for f in jogo.fields}
        assert "100/100" in campos_j["Saúde"] and campos_j["Inventário"] == "*Vazio*"
        assert campos_j["Escolhas marcantes"] == "*Nenhuma*"
    asyncio.run(main())


def test_ficha_do_mestre_cabe_nos_limites_do_discord_mesmo_com_tudo_no_maximo(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        ficha = {"nome": "A" * 15 + " " + "B" * 16, "idade": 50, "cargo_id": 1}
        for etapa in ("dados", "visual"):
            for c in catalogo.template["etapas"][etapa]["campos"]:
                ficha.setdefault(c["id"], "x" * c["max"])
        ficha["idade"] = 50
        ficha.update({h: 10 for h in ("forca", "percepcao", "resistencia", "carisma", "inteligencia", "agilidade", "sorte")})
        jogo = {"personagem": ficha["nome"], "saude": 100, "saude_max": 100, "status": "x" * 100, "local": "y" * 100}
        embeds = bot.embeds.ficha_para_o_mestre(1, ficha, jogo, {f"item_{i}": 9 for i in range(60)},
                                                {"medo": 100, "confianca": 100, "contaminacao_fungica": 100},
                                                [{"marca": f"marca_{i}"} for i in range(80)], 1)
        # o serviço envia (dados + visual) e (habilidades + jogo) em mensagens separadas
        assert sum(len(e) for e in embeds[:2]) <= 6000 and sum(len(e) for e in embeds[2:]) <= 6000
        assert sum(len(e) for e in embeds) > 6000  # com tudo no máximo, uma mensagem só NÃO caberia
        for e in embeds:
            assert len(e.fields) <= 25 and all(len(f.value) <= 1024 for f in e.fields)
            assert len(e.description or "") <= 4096
    asyncio.run(main())


def test_nome_ja_usado_volta_para_os_dados_sem_criar_cargo(settings, catalogo):
    async def main():
        bot, canal_fichas = await bot_de_criacao(settings, catalogo)
        guild1, primeiro = _jogador(1)
        v1 = CriacaoView(bot, primeiro)
        await preencher_tudo(v1, primeiro)
        await botao_por_texto(v1, "Enviar").callback(interacao_com_servidor(primeiro, guild1))

        guild2, segundo = _jogador(2)
        v2 = CriacaoView(bot, segundo)
        await preencher_tudo(v2, segundo, dados={**DADOS_OK, "nome": "STEFANO sero"})
        inter = interacao_com_servidor(segundo, guild2)
        await botao_por_texto(v2, "Enviar").callback(inter)

        assert v2.pagina == "dados" and not v2.enviando and not v2.is_finished()
        assert "Já existe um personagem" in v2.alerta
        assert all(c.name != "STEFANO SERO" for c in guild2.roles) and segundo.nick is None
        assert await bot.fichas.obter(2) is None and canal_fichas.send.await_count == 2  # só as 2 mensagens do primeiro
        assert inter.edit_original_response.await_args.kwargs["view"] is v2  # o jogador pode corrigir e reenviar
    asyncio.run(main())


def test_sem_permissao_a_ficha_e_salva_e_os_avisos_vao_ao_jogador_e_ao_mestre(settings, catalogo):
    async def main():
        bot, canal_fichas = await bot_de_criacao(settings, catalogo)
        guild, membro = _jogador()
        guild.falha_ao_criar = erro_http()
        membro.falhas["edit"] = erro_http()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        inter = interacao_com_servidor(membro, guild)
        await botao_por_texto(view, "Enviar").callback(inter)

        assert (await bot.fichas.obter(1))["nome"] == "STEFANO SERO"  # nada se perdeu
        final = inter.edit_original_response.await_args.kwargs["embed"]
        assert "Ficha enviada" in final.title and "Gerenciar Cargos" in final.fields[0].value
        content = canal_fichas.send.await_args_list[0].kwargs["content"]
        assert content.startswith("⚠️ **Atenção, mestre:**") and "Gerenciar Cargos" in content and "apelido" in content.lower()
        assert (await bot.fichas.obter(1))["cargo_id"] is None
    asyncio.run(main())


def test_canal_de_fichas_inexistente_vira_aviso_sem_perder_a_ficha(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo, fichas_ok=False)
        guild, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        inter = interacao_com_servidor(membro, guild)
        await botao_por_texto(view, "Enviar").callback(inter)
        final = inter.edit_original_response.await_args.kwargs["embed"]
        assert "canal de fichas" in final.fields[0].value
        assert (await bot.fichas.obter(1)) is not None and (await bot.fichas.obter(1))["mensagem_id"] is None
    asyncio.run(main())


def test_canal_de_fichas_sem_permissao_vira_aviso(settings, catalogo):
    async def main():
        bot, canal_fichas = await bot_de_criacao(settings, catalogo)
        canal_fichas.send = AsyncMock(side_effect=erro_http())
        guild, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        inter = interacao_com_servidor(membro, guild)
        await botao_por_texto(view, "Enviar").callback(inter)
        assert "Não consegui enviar a ficha" in inter.edit_original_response.await_args.kwargs["embed"].fields[0].value
    asyncio.run(main())


def test_erro_inesperado_deixa_o_jogador_tentar_de_novo(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        bot.criacao.concluir = AsyncMock(side_effect=RuntimeError("disco cheio"))
        guild, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro)
        inter = interacao_com_servidor(membro, guild)
        await botao_por_texto(view, "Enviar").callback(inter)
        assert not view.enviando and "Algo deu errado" in view.alerta and not view.is_finished()
    asyncio.run(main())


def test_enviar_com_a_tabela_incompleta_nao_envia(settings, catalogo):
    async def main():
        bot, canal_fichas = await bot_de_criacao(settings, catalogo)
        guild, membro = _jogador()
        view = CriacaoView(bot, membro)
        await preencher_tudo(view, membro, pontos={**HABILIDADES_OK, "sorte": 2})
        inter = interacao_com_servidor(membro, guild)
        await view._enviar(inter)  # mesmo chamando "na marra", o envio é recusado
        assert "exatamente os pontos" in view.alerta and await bot.fichas.obter(1) is None
        canal_fichas.send.assert_not_awaited()
    asyncio.run(main())


def test_servico_aplica_a_regra_do_mestre_se_chegar_mais_de_21(settings, catalogo):
    async def main():
        bot, _ = await bot_de_criacao(settings, catalogo)
        guild, membro = _jogador()
        valores = {**DADOS_OK, **VISUAL_OK, "nome": "STEFANO SERO", "idade": 30, "vicios": None,
                   "acessorios": None, "tatuagens": None, "referencias": None}
        acima = {"forca": 10, "percepcao": 3, "resistencia": 3, "carisma": 3, "inteligencia": 2, "agilidade": 2, "sorte": 2}
        resultado = await bot.criacao.concluir(guild, membro, valores, acima)  # 25 pontos
        assert resultado.ficha["forca"] == 6 and sum(
            resultado.ficha[h] for h in ("forca", "percepcao", "resistencia", "carisma", "inteligencia", "agilidade", "sorte")) == 21
        # e abaixo de 21 é recusado, apontando o passo das habilidades
        from billybot.services.criacao import ErroDeEnvio
        with pytest.raises(ErroDeEnvio) as erro:
            await bot.criacao.concluir(guild, MembroFalso(2, guild=guild), {**valores, "nome": "OUTRO NOME"},
                                       {**acima, "forca": 5})
        assert erro.value.pagina == "habilidades"
    asyncio.run(main())
