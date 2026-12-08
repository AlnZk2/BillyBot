import asyncio

import pytest

from billybot.core.ficha_regras import HABILIDADES
from billybot.services.banco import Banco
from billybot.services.estados import Estados, VariavelDesconhecida
from billybot.services.fichas import FichaExistente, Fichas, NomeEmUso
from billybot.services.memoria import Memoria
from billybot.services.personagens import Personagens

DADOS = {
    "nome": "STEFANO SERO", "idade": 30, "trabalho": "Mecânico", "historia": "Uma história longa o bastante.",
    "experiencias": "Consertos.", "vicios": None, "cabelo": "Castanho", "caracteristicas_faciais": "Barba",
    "caracteristicas_corporais": "Alto", "vestimenta": "Jaqueta", "acessorios": None, "tatuagens": None,
    "referencias": None,
}
HAB = dict(zip(HABILIDADES, (3, 3, 3, 3, 3, 3, 3)))
INICIAIS = {"medo": 0, "confianca": 50, "contaminacao_fungica": 0}
DEFINICOES = {
    "medo": {"nome": "Medo", "minimo": 0, "maximo": 100, "inicial": 0},
    "confianca": {"nome": "Confiança", "minimo": 0, "maximo": 100, "inicial": 50},
}


def _rodar(tmp_path, corpo):
    async def main():
        banco = Banco(tmp_path / "b.sqlite")
        await banco.iniciar()
        await corpo(banco)
    asyncio.run(main())


def test_salvar_cria_ficha_personagem_de_jogo_e_estados(tmp_path):
    async def corpo(banco):
        fichas, personagens = Fichas(banco), Personagens(banco)
        ficha = await fichas.salvar(1, DADOS, HAB, INICIAIS)
        assert ficha["nome"] == "STEFANO SERO" and ficha["idade"] == 30 and ficha["vicios"] is None
        assert Fichas.habilidades_de(ficha) == HAB
        jogo = await personagens.obter(1)  # o /sheet já funciona
        assert jogo["personagem"] == "STEFANO SERO" and jogo["saude"] == jogo["saude_max"] == 100
        assert await Estados(banco).obter(1) == INICIAIS
    _rodar(tmp_path, corpo)


def test_nao_cria_duas_fichas_para_o_mesmo_jogador(tmp_path):
    async def corpo(banco):
        fichas = Fichas(banco)
        await fichas.salvar(1, DADOS, HAB)
        with pytest.raises(FichaExistente):
            await fichas.salvar(1, {**DADOS, "nome": "OUTRO NOME"}, HAB)
    _rodar(tmp_path, corpo)


def test_nome_repetido_e_recusado_sem_diferenciar_maiusculas(tmp_path):
    async def corpo(banco):
        fichas = Fichas(banco)
        await fichas.salvar(1, DADOS, HAB)
        assert await fichas.nome_em_uso("stefano sero") is True
        with pytest.raises(NomeEmUso):
            await fichas.salvar(2, {**DADOS, "nome": "Stefano Sero"}, HAB)
        assert await fichas.obter(2) is None
        assert await Personagens(banco).obter(2) is None  # nada foi gravado pela metade
    _rodar(tmp_path, corpo)


def test_salvar_e_tudo_ou_nada(tmp_path):
    async def corpo(banco):
        fichas = Fichas(banco)
        with pytest.raises(Exception):
            await fichas.salvar(1, DADOS, {**HAB, "forca": 99})  # estoura o CHECK do banco
        assert await fichas.obter(1) is None
        assert await Personagens(banco).obter(1) is None
        assert await Estados(banco).obter(1) == {}
    _rodar(tmp_path, corpo)


def test_ficha_nova_mantem_o_personagem_criado_antes_pelo_mestre(tmp_path):
    async def corpo(banco):
        personagens = Personagens(banco)
        await personagens.criar(1, "Nome Antigo")
        await personagens.ajustar_saude(1, "-", 40)
        await personagens.dar_item(1, "stimpak", 2)
        await Fichas(banco).salvar(1, DADOS, HAB, INICIAIS)
        jogo = await personagens.obter(1)
        assert jogo["personagem"] == "STEFANO SERO" and jogo["saude"] == 60  # a saúde não volta a 100
        assert await personagens.inventario(1) == {"stimpak": 2}
    _rodar(tmp_path, corpo)


def test_cargo_mensagem_e_apagar(tmp_path):
    async def corpo(banco):
        fichas, personagens = Fichas(banco), Personagens(banco)
        await fichas.salvar(1, DADOS, HAB, INICIAIS)
        await personagens.dar_item(1, "stimpak", 1)
        await fichas.definir_cargo(1, 555)
        await fichas.definir_mensagem(1, 777)
        ficha = await fichas.obter(1)
        assert ficha["cargo_id"] == 555 and ficha["mensagem_id"] == 777

        antiga = await fichas.apagar(1)
        assert antiga["nome"] == "STEFANO SERO"
        assert await fichas.obter(1) is None and await Estados(banco).obter(1) == {}
        assert await personagens.inventario(1) == {"stimpak": 1}  # o jogo do jogador continua
        assert await fichas.apagar(1) is None
        # e o nome fica livre para outro jogador
        await fichas.salvar(2, DADOS, HAB)
    _rodar(tmp_path, corpo)


def test_estados_garantir_definir_e_ajustar(tmp_path):
    async def corpo(banco):
        estados = Estados(banco)
        assert await estados.garantir(1, DEFINICOES) == {"confianca": 50, "medo": 0}
        await estados.definir(1, "medo", 30, DEFINICOES)
        assert await estados.garantir(1, DEFINICOES) == {"confianca": 50, "medo": 30}  # não sobrescreve
        assert await estados.ajustar(1, "medo", +80, DEFINICOES) == 100  # respeita o máximo
        assert await estados.ajustar(1, "confianca", -80, DEFINICOES) == 0  # respeita o mínimo
        assert await estados.definir(1, "medo", -5, DEFINICOES) == 0
        assert await estados.ajustar(2, "confianca", 10, DEFINICOES) == 60  # parte do valor inicial
        with pytest.raises(VariavelDesconhecida):
            await estados.definir(1, "sede", 1, DEFINICOES)
        with pytest.raises(VariavelDesconhecida):
            await estados.ajustar(1, "sede", 1, DEFINICOES)
    _rodar(tmp_path, corpo)


def test_contexto_da_conversa_ja_carrega_o_humor(tmp_path):
    async def corpo(banco):
        await Fichas(banco).salvar(1, DADOS, HAB, INICIAIS)
        contexto = await Memoria(banco).contexto(1)
        assert contexto.estado == INICIAIS
        assert (await Memoria(banco).contexto(2)).estado == {}
    _rodar(tmp_path, corpo)


def test_config_guarda_e_apaga(tmp_path):
    async def corpo(banco):
        assert await banco.config_obter("painel") is None
        await banco.config_definir("painel", "1:2")
        await banco.config_definir("painel", "3:4")  # sobrescreve
        assert await banco.config_obter("painel") == "3:4"
        await banco.config_apagar("painel")
        assert await banco.config_obter("painel") is None
    _rodar(tmp_path, corpo)
