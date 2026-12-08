import asyncio
import sqlite3

import pytest

from billybot.services.banco import MIGRACOES, Banco


def test_iniciar_cria_as_tabelas_e_pode_rodar_duas_vezes(tmp_path):
    async def main():
        banco = Banco(tmp_path / "pasta_nova" / "b.sqlite")  # a pasta ainda não existe
        assert await banco.iniciar() == len(MIGRACOES)
        assert await banco.iniciar() == len(MIGRACOES)
        tabelas = {l["name"] for l in await banco.consultar("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"jogadores", "inventario", "execucoes", "visitas", "escolhas", "marcas",
                "fichas", "estados", "config"} <= tabelas
    asyncio.run(main())


def test_banco_na_versao_1_e_atualizado_ate_a_versao_atual(tmp_path):
    caminho = tmp_path / "b.sqlite"
    conexao = sqlite3.connect(caminho)
    conexao.executescript("BEGIN;" + MIGRACOES[0] + "PRAGMA user_version = 1;COMMIT;")
    conexao.execute("INSERT INTO jogadores (discord_id, personagem, saude) VALUES (1, 'Eli', 100)")
    conexao.commit()
    conexao.close()

    async def main():
        banco = Banco(caminho)
        assert await banco.iniciar() == len(MIGRACOES) == 3
        assert (await banco.consultar_um("SELECT personagem FROM jogadores"))["personagem"] == "Eli"  # dados mantidos
        for tabela_nova in ("marcas", "fichas", "estados", "config"):
            assert await banco.consultar(f"SELECT * FROM {tabela_nova}") == []  # tabelas das versões 2 e 3 existem
    asyncio.run(main())


def test_erro_dentro_da_transacao_desfaz_tudo(tmp_path):
    async def main():
        banco = Banco(tmp_path / "b.sqlite")
        await banco.iniciar()

        def operacao(conexao):
            conexao.execute("INSERT INTO jogadores (discord_id, personagem, saude) VALUES (1, 'Eli', 100)")
            raise RuntimeError("falhou no meio")

        with pytest.raises(RuntimeError):
            await banco.executar(operacao)
        assert await banco.consultar("SELECT * FROM jogadores") == []
    asyncio.run(main())


def test_apagar_execucao_apaga_visitas_e_escolhas(tmp_path):
    async def main():
        banco = Banco(tmp_path / "b.sqlite")
        await banco.iniciar()

        def operacao(c):
            c.execute("INSERT INTO execucoes (id, discord_id, conversa) VALUES (1, 1, 'x')")
            c.execute("INSERT INTO visitas (execucao_id, discord_id, conversa, no) VALUES (1, 1, 'x', 'a')")
            c.execute("INSERT INTO escolhas (execucao_id, discord_id, conversa, de_no, texto) VALUES (1, 1, 'x', 'a', 't')")
            c.execute("DELETE FROM execucoes WHERE id = 1")

        await banco.executar(operacao)
        assert await banco.consultar("SELECT * FROM visitas") == []
        assert await banco.consultar("SELECT * FROM escolhas") == []
    asyncio.run(main())
