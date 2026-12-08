import asyncio

import discord

from billybot.services import servidor
from helpers import CargoFalso, MembroFalso, ServidorFalso, erro_http


def _cenario(cargos=None):
    guild = ServidorFalso(cargos=cargos)
    return guild, MembroFalso(1, guild=guild, cargos=[c for c in (cargos or []) if c.name == "ESPECTADOR"])


def test_aplicar_ficha_cria_cargo_tira_espectador_e_muda_apelido():
    async def main():
        guild, membro = _cenario([CargoFalso("ESPECTADOR")])
        res = await servidor.aplicar_ficha(guild, membro, "STEFANO SERO", 0x3498DB, "ESPECTADOR")
        assert res.avisos == [] and res.apelido_alterado
        assert res.cargo.name == "STEFANO SERO" and res.cargo.colour.value == 0x3498DB
        assert [c.name for c in membro.roles] == ["STEFANO SERO"]  # o ESPECTADOR saiu
        assert membro.nick == "STEFANO SERO"
    asyncio.run(main())


def test_sem_permissao_de_cargos_vira_aviso_e_o_apelido_ainda_muda():
    async def main():
        guild, membro = _cenario()
        guild.falha_ao_criar = erro_http()
        res = await servidor.aplicar_ficha(guild, membro, "STEFANO SERO", 0x3498DB, "ESPECTADOR")
        assert res.cargo is None and any("Gerenciar Cargos" in a for a in res.avisos)
        assert membro.nick == "STEFANO SERO"
    asyncio.run(main())


def test_nao_da_para_renomear_o_dono_do_servidor():
    async def main():
        guild, membro = _cenario()
        membro.falhas["edit"] = erro_http()
        res = await servidor.aplicar_ficha(guild, membro, "STEFANO SERO", 0x3498DB, "ESPECTADOR")
        assert not res.apelido_alterado and any("apelido" in a.lower() for a in res.avisos)
        assert res.cargo is not None  # o cargo foi criado normalmente
    asyncio.run(main())


def test_erro_generico_do_discord_tambem_vira_aviso():
    async def main():
        guild, membro = _cenario()
        guild.falha_ao_criar = erro_http(discord.HTTPException, "limite de 250 cargos")
        res = await servidor.aplicar_ficha(guild, membro, "STEFANO SERO", 0x3498DB, "ESPECTADOR")
        assert any("limite de 250 cargos" in a for a in res.avisos)
    asyncio.run(main())


def test_falha_ao_tirar_o_espectador_nao_derruba_nada():
    async def main():
        guild, membro = _cenario([CargoFalso("ESPECTADOR")])
        membro.falhas["remove_roles"] = erro_http()
        res = await servidor.aplicar_ficha(guild, membro, "STEFANO SERO", 0x3498DB, "ESPECTADOR")
        assert any("ESPECTADOR" in a for a in res.avisos) and res.cargo is not None
    asyncio.run(main())


def test_dar_espectador_usa_o_cargo_existente_ou_cria_um_cinza():
    async def main():
        existente = CargoFalso("ESPECTADOR", 0xABCDEF)
        guild, membro = _cenario([existente])
        assert await servidor.dar_espectador(membro, "ESPECTADOR") is existente
        assert membro.roles == [existente] and len(guild.roles) == 1

        guild2, membro2 = _cenario()
        cargo = await servidor.dar_espectador(membro2, "ESPECTADOR")
        assert cargo.name == "ESPECTADOR" and cargo.colour.value == servidor.COR_ESPECTADOR
        assert membro2.roles == [cargo]
    asyncio.run(main())


def test_dar_espectador_sem_permissao_devolve_none():
    async def main():
        guild, membro = _cenario()
        guild.falha_ao_criar = erro_http()
        assert await servidor.dar_espectador(membro, "ESPECTADOR") is None
    asyncio.run(main())


def test_desfazer_ficha_apaga_cargo_limpa_apelido_e_devolve_espectador():
    async def main():
        cargo = CargoFalso("STEFANO SERO")
        guild = ServidorFalso(cargos=[cargo])
        membro = MembroFalso(1, guild=guild, cargos=[cargo])
        membro.nick = "STEFANO SERO"
        avisos = await servidor.desfazer_ficha(guild, membro, cargo.id, "ESPECTADOR")
        assert avisos == [] and cargo.apagado and membro.nick is None
        assert [c.name for c in membro.roles if c.name == "ESPECTADOR"] == ["ESPECTADOR"]
    asyncio.run(main())
