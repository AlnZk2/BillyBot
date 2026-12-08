import asyncio

import pytest

from billybot.services.banco import Banco
from billybot.services.personagens import (
    ItemInsuficiente,
    PersonagemInexistente,
    Personagens,
    interpretar_saude,
)


def _rodar(tmp_path, corpo):
    async def main():
        banco = Banco(tmp_path / "b.sqlite")
        await banco.iniciar()
        await corpo(Personagens(banco))
    asyncio.run(main())


def test_interpretar_saude():
    assert interpretar_saude("+10") == ("+", 10)
    assert interpretar_saude("-5") == ("-", 5)
    assert interpretar_saude("=80") == ("=", 80)
    assert interpretar_saude("80") == ("=", 80)
    assert interpretar_saude(" - 7 ") == ("-", 7)
    for ruim in ("", "abc", "+", "10%", "--3"):
        with pytest.raises(ValueError):
            interpretar_saude(ruim)


def test_criar_e_renomear_mantem_a_saude(tmp_path):
    async def corpo(p):
        assert await p.obter(1) is None
        ficha = await p.criar(1, "  Eli Moreira  ")
        assert ficha["personagem"] == "Eli Moreira" and ficha["saude"] == ficha["saude_max"] == 100
        assert ficha["status"] and ficha["local"] == "Subsolo 57"
        await p.ajustar_saude(1, "-", 40)
        assert (await p.criar(1, "Eli M."))["personagem"] == "Eli M."
        assert (await p.obter(1))["saude"] == 60  # renomear não cura
    _rodar(tmp_path, corpo)


def test_saude_cura_fere_define_e_respeita_os_limites(tmp_path):
    async def corpo(p):
        await p.criar(1, "Eli")
        assert await p.ajustar_saude(1, "-", 30) == 70
        assert await p.ajustar_saude(1, "+", 10) == 80
        assert await p.ajustar_saude(1, "+", 500) == 100   # não passa do máximo
        assert await p.ajustar_saude(1, "-", 500) == 0     # não fica negativa
        assert await p.ajustar_saude(1, "=", 55) == 55
        assert await p.ajustar_saude(1, "=", 999) == 100
    _rodar(tmp_path, corpo)


def test_status_e_local(tmp_path):
    async def corpo(p):
        await p.criar(1, "Eli")
        await p.definir_status(1, " Contaminado ")
        await p.definir_local(1, "Corredor leste")
        ficha = await p.obter(1)
        assert ficha["status"] == "Contaminado" and ficha["local"] == "Corredor leste"
    _rodar(tmp_path, corpo)


def test_inventario_soma_e_retira(tmp_path):
    async def corpo(p):
        await p.criar(1, "Eli")
        assert await p.inventario(1) == {}
        assert await p.dar_item(1, "sucata_metal", 3) == 3
        assert await p.dar_item(1, "sucata_metal") == 4
        await p.dar_itens(1, {"mochila": 1, "stimpak": 2})
        assert await p.inventario(1) == {"mochila": 1, "sucata_metal": 4, "stimpak": 2}
        assert await p.tirar_item(1, "sucata_metal", 3) == 1
        assert await p.tirar_item(1, "sucata_metal") == 0
        assert "sucata_metal" not in await p.inventario(1)  # zerou: sai do inventário
    _rodar(tmp_path, corpo)


def test_nao_da_para_tirar_mais_do_que_tem(tmp_path):
    async def corpo(p):
        await p.criar(1, "Eli")
        await p.dar_item(1, "stimpak", 1)
        with pytest.raises(ItemInsuficiente):
            await p.tirar_item(1, "stimpak", 2)
        with pytest.raises(ItemInsuficiente):
            await p.tirar_item(1, "radaway")
        assert await p.inventario(1) == {"stimpak": 1}  # nada mudou
    _rodar(tmp_path, corpo)


def test_sem_personagem_tudo_falha_com_a_mesma_excecao(tmp_path):
    async def corpo(p):
        for chamada in (
            p.ajustar_saude(9, "+", 1),
            p.definir_status(9, "x"),
            p.definir_local(9, "x"),
            p.dar_item(9, "stimpak"),
            p.dar_itens(9, {"stimpak": 1}),
            p.tirar_item(9, "stimpak"),
        ):
            with pytest.raises(PersonagemInexistente):
                await chamada
    _rodar(tmp_path, corpo)


def test_dar_itens_e_tudo_ou_nada(tmp_path):
    async def corpo(p):
        await p.criar(1, "Eli")
        with pytest.raises(Exception):
            await p.dar_itens(1, {"stimpak": 1, "radaway": -5})  # quantidade inválida estoura o CHECK
        assert await p.inventario(1) == {}  # o stimpak também não entrou
    _rodar(tmp_path, corpo)
