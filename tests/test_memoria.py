import asyncio

from billybot.core.motor import Sessao
from billybot.services.banco import Banco
from billybot.services.memoria import Memoria
from billybot.services.personagens import Personagens


def _rodar(tmp_path, corpo):
    async def main():
        banco = Banco(tmp_path / "b.sqlite")
        await banco.iniciar()
        await corpo(Memoria(banco), Personagens(banco), banco)
    asyncio.run(main())


def test_contexto_junta_marcas_e_inventario(tmp_path):
    async def corpo(memoria, personagens, banco):
        await personagens.criar(1, "Eli")
        await personagens.dar_item(1, "mochila", 1)
        await memoria.adicionar_marca(1, "roubou_relogio")
        contexto = await memoria.contexto(1)
        assert contexto.marcas == {"roubou_relogio"} and contexto.itens == {"mochila": 1}
        vazio = await memoria.contexto(2)
        assert vazio.marcas == set() and vazio.itens == {}
    _rodar(tmp_path, corpo)


def test_registrar_grava_visitas_escolhas_e_marcas(tmp_path, catalogo):
    async def corpo(memoria, personagens, banco):
        conversa = catalogo.conversas["prologo"]
        sessao = Sessao(conversa)
        sessao.escolher(0)                                        # despertar -> levantar
        sessao.escolher(0)                                        # levantar -> camaras
        indice = next(i for i, o in sessao.opcoes_visiveis() if "relógio" in o["texto"])
        sessao.escolher(indice)                                   # camaras -> roubar (marca)

        execucao = await memoria.iniciar_execucao(1, "prologo")
        await memoria.registrar(execucao, 1, "prologo", sessao.drenar_eventos())

        visitas = [v["no"] for v in await banco.consultar("SELECT no FROM visitas ORDER BY id")]
        assert visitas == ["despertar", "levantar", "camaras", "roubar"]
        escolhas = await banco.consultar("SELECT de_no, para_no FROM escolhas ORDER BY id")
        assert [(e["de_no"], e["para_no"]) for e in escolhas] == [
            ("despertar", "levantar"), ("levantar", "camaras"), ("camaras", "roubar"),
        ]
        assert [m["marca"] for m in await memoria.marcas(1)] == ["roubou_relogio"]
    _rodar(tmp_path, corpo)


def test_marca_repetida_nao_duplica(tmp_path):
    async def corpo(memoria, personagens, banco):
        assert await memoria.adicionar_marca(1, "x") is True
        assert await memoria.adicionar_marca(1, "x") is False
        assert len(await memoria.marcas(1)) == 1
        assert await memoria.remover_marca(1, "x") is True
        assert await memoria.remover_marca(1, "x") is False
    _rodar(tmp_path, corpo)


def test_finalizar_e_resumo(tmp_path):
    async def corpo(memoria, personagens, banco):
        a = await memoria.iniciar_execucao(1, "prologo")
        await memoria.registrar(a, 1, "prologo", [("visita", "despertar"), ("visita", "levantar")])
        await memoria.finalizar_execucao(a, "fim_prologo", "terminou")
        b = await memoria.iniciar_execucao(1, "prologo")
        await memoria.registrar(b, 1, "prologo", [("visita", "despertar")])
        await memoria.finalizar_execucao(b, "corredor", "expirou")

        resumo = await memoria.resumo(1)
        assert resumo == [{"conversa": "prologo", "execucoes": 2, "cartas": 2, "ultimo_final": "corredor"}]
        assert await memoria.resumo(2) == []
    _rodar(tmp_path, corpo)


def test_esquecer_uma_conversa_ou_tudo(tmp_path):
    async def corpo(memoria, personagens, banco):
        for conversa in ("prologo", "deuzebio"):
            execucao = await memoria.iniciar_execucao(1, conversa)
            await memoria.registrar(execucao, 1, conversa, [("visita", "a"), ("marca", f"m_{conversa}", "a")])
        await memoria.adicionar_marca(1, "do_mestre")  # criada à mão (conversa = 'mestre')
        outro = await memoria.iniciar_execucao(2, "prologo")
        await memoria.registrar(outro, 2, "prologo", [("visita", "a")])

        apagado = await memoria.esquecer(1, "prologo")
        assert apagado == {"execucoes": 1, "marcas": 1}
        assert {m["marca"] for m in await memoria.marcas(1)} == {"m_deuzebio", "do_mestre"}
        assert len(await banco.consultar("SELECT * FROM visitas WHERE discord_id = 1")) == 1

        apagado = await memoria.esquecer(1)
        assert apagado == {"execucoes": 1, "marcas": 2}
        assert await memoria.marcas(1) == []
        assert len(await banco.consultar("SELECT * FROM visitas WHERE discord_id = 2")) == 1  # outro jogador intacto
    _rodar(tmp_path, corpo)
