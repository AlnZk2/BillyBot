import itertools

from billybot.core.motor import Sessao, aplicar_variaveis

CATEGORIAS = ["pacifica", "normal", "agressiva"]


def _clicar_abordagem(sessao, abordagem):
    for indice, opcao in sessao.opcoes_visiveis():
        if opcao.get("abordagem") == abordagem:
            return sessao.escolher(indice)
    raise AssertionError(f"sem opção {abordagem} em {sessao.no_atual}")


def _clicar_texto(sessao, trecho):
    for indice, opcao in sessao.opcoes_visiveis():
        if trecho in opcao["texto"]:
            return sessao.escolher(indice)
    raise AssertionError(f"sem opção '{trecho}' em {sessao.no_atual}")


def test_todas_as_243_combinacoes_do_deuzebio(catalogo):
    conversa = catalogo.conversas["deuzebio"]
    for combo in itertools.product(CATEGORIAS, repeat=5):
        sessao = Sessao(conversa)
        for posicao, abordagem in enumerate(combo):
            assert _clicar_abordagem(sessao, abordagem) == (posicao < 4)
        contagem = {c: combo.count(c) for c in CATEGORIAS}
        lideres = [c for c in CATEGORIAS if contagem[c] == max(contagem.values())]
        esperado = lideres[0] if len(lideres) == 1 else "normal"  # empate vira normal
        assert sessao.no_atual == f"final_{esperado}" and sessao.encerrada


def test_dialogo_secreto_com_o_codigo_certo(catalogo):
    sessao = Sessao(catalogo.conversas["deuzebio"])
    _clicar_abordagem(sessao, "normal")
    _clicar_abordagem(sessao, "normal")
    assert any(o["texto"] == "???" for _, o in sessao.opcoes_visiveis())
    _clicar_texto(sessao, "???")
    _clicar_texto(sessao, "Paraíso")
    assert sessao.no_atual == "segredo_1" and len(sessao.opcoes_visiveis()) == 1
    assert sessao.escolher(0) is False
    assert sessao.no_atual == "segredo_2" and sessao.encerrada


def test_codigo_errado_esconde_o_botao_e_preserva_pontos(catalogo):
    sessao = Sessao(catalogo.conversas["deuzebio"])
    _clicar_abordagem(sessao, "pacifica")
    _clicar_abordagem(sessao, "pacifica")
    _clicar_texto(sessao, "???")
    _clicar_texto(sessao, "Éden")
    assert sessao.no_atual == "codigo_errado"
    _clicar_texto(sessao, "Continuar")
    assert sessao.no_atual == "carta3"
    assert not any(o["texto"] == "???" for _, o in sessao.opcoes_visiveis())
    assert sum(sessao.pontos.values()) == 2


def test_encerrar_nao_muda_de_no(catalogo):
    sessao = Sessao(catalogo.conversas["stefano"])
    assert _clicar_texto(sessao, "Preciso ir") is False
    assert sessao.no_atual == "inicio" and sessao.encerrada


def test_humor_inicial_vem_do_json_e_aparece_no_resumo(catalogo):
    sessao = Sessao(catalogo.conversas["prologo"])
    assert sessao.humor == {"medo": 20, "esperanca": 10}
    assert "Humor: medo 20 | esperanca 10" in sessao.resumo()
    # a sessão tem uma cópia: mudar não altera o JSON carregado
    sessao.humor["medo"] = 99
    assert catalogo.conversas["prologo"]["humor"]["medo"] == 20


def test_prologo_alcanca_o_fim_depois_de_qualquer_escolha(catalogo):
    """Percorre o prólogo escolhendo sempre uma opção que ainda não foi usada naquele nó."""
    conversa = catalogo.conversas["prologo"]
    for primeira in range(2):
        sessao = Sessao(conversa)
        sessao.escolher(primeira)
        visitas = {}
        for _ in range(40):
            if sessao.encerrada:
                break
            opcoes = sessao.opcoes_visiveis()
            n = visitas.get(sessao.no_atual, 0)
            visitas[sessao.no_atual] = n + 1
            sessao.escolher(opcoes[n % len(opcoes)][0])
        assert sessao.encerrada, "o prólogo ficou preso em um laço"
        assert sessao.no_atual == "fim_prologo"


def test_codigo_do_cofre_falado_digito_a_digito(catalogo):
    conversa = catalogo.conversas["deuzebio"]
    fala = conversa["nos"]["segredo_2"]["fala"]
    assert "5, 7, 3, 0" in aplicar_variaveis(fala, conversa, "Alan", para_voz=True)
    assert "5730" in aplicar_variaveis(fala, conversa, "Alan")


# ====================================================================== itens 3 e 4: marcas, itens e condições
import pytest

from billybot.core.motor import Contexto, condicao_atendida


def _mini(**extra):
    """Conversa pequena para testar uma regra de cada vez."""
    conversa = {
        "id": "mini",
        "npc": "Teste",
        "inicio": "a",
        "nos": {
            "a": {
                "narracao": "Início.",
                "opcoes": [
                    {"texto": "Pegar o item", "proximo": "b", "marca": "pegou", "se": {"sem_marca": "pegou"}},
                    {"texto": "Usar a chave", "proximo": "c", "se": {"item": "chave"}},
                    {"texto": "Seguir", "proximo": "d"},
                ],
            },
            "b": {"narracao": "Pegou.", "da_itens": {"chave": 1}, "opcoes": [{"texto": "Voltar", "proximo": "a"}]},
            "c": {"narracao": "Abriu.", "marca": "abriu", "opcoes": []},
            "d": {
                "narracao": "Fim comum.",
                "variantes": [{"se": {"marca": "pegou"}, "narracao": "Fim de quem pegou."}],
                "opcoes": [],
            },
        },
    }
    conversa.update(extra)
    return conversa


@pytest.mark.parametrize("se, marcas, itens, esperado", [
    (None, set(), {}, True),
    ({}, set(), {}, True),
    ({"marca": "a"}, {"a"}, {}, True),
    ({"marca": "a"}, set(), {}, False),
    ({"marca": ["a", "b"]}, {"a"}, {}, False),          # lista = todas precisam valer
    ({"marca": ["a", "b"]}, {"a", "b"}, {}, True),
    ({"sem_marca": "a"}, {"a"}, {}, False),
    ({"sem_marca": "a"}, set(), {}, True),
    ({"item": "chave"}, set(), {"chave": 1}, True),
    ({"item": "chave"}, set(), {}, False),
    ({"item": "chave"}, set(), {"chave": 0}, False),
    ({"sem_item": "chave"}, set(), {"chave": 2}, False),
    ({"sem_item": "chave"}, set(), {}, True),
    ({"marca": "a", "item": "chave"}, {"a"}, {}, False),  # todas as chaves precisam valer
    ({"marca": "a", "item": "chave"}, {"a"}, {"chave": 1}, True),
])
def test_condicao_atendida(se, marcas, itens, esperado):
    assert condicao_atendida(se, Contexto(set(marcas), dict(itens))) is esperado


def test_opcao_com_se_so_aparece_quando_a_condicao_vale():
    sessao = Sessao(_mini())
    assert [o["texto"] for _, o in sessao.opcoes_visiveis()] == ["Pegar o item", "Seguir"]
    sessao.escolher(0)  # pegar: cria a marca e entrega a chave
    assert sessao.no_atual == "b"
    sessao.escolher(0)  # voltar
    textos = [o["texto"] for _, o in sessao.opcoes_visiveis()]
    assert textos == ["Usar a chave", "Seguir"]  # "Pegar" sumiu (marca) e "Usar" apareceu (item)


def test_marca_e_item_da_propria_conversa_valem_na_hora():
    sessao = Sessao(_mini())
    sessao.escolher(0)
    assert "pegou" in sessao.contexto.marcas and sessao.contexto.itens == {"chave": 1}


def test_variante_troca_so_os_campos_permitidos():
    sem = Sessao(_mini())
    sem.no_atual = "d"
    assert sem.no["narracao"] == "Fim comum."
    com = Sessao(_mini(), Contexto(marcas={"pegou"}))
    com.no_atual = "d"
    assert com.no["narracao"] == "Fim de quem pegou."
    assert "variantes" not in com.no and com.no["opcoes"] == []


def test_itens_do_no_sao_entregues_so_uma_vez_por_conversa():
    sessao = Sessao(_mini(), Contexto(marcas={"x"}))
    sessao.escolher(0)  # a -> b (entrega a chave)
    sessao.escolher(0)  # b -> a
    sessao.contexto.marcas.discard("pegou")  # deixa "Pegar" disponível de novo
    sessao.escolher(0)  # a -> b outra vez
    entregas = [e for e in sessao.drenar_eventos() if e[0] == "itens"]
    assert len(entregas) == 1 and sessao.contexto.itens == {"chave": 1}


def test_eventos_saem_na_ordem_e_a_fila_esvazia():
    sessao = Sessao(_mini())
    sessao.escolher(0)
    eventos = sessao.drenar_eventos()
    assert [e[0] for e in eventos] == ["visita", "escolha", "marca", "visita", "itens"]
    assert eventos[0] == ("visita", "a")
    assert eventos[1][1] == {"de": "a", "texto": "Pegar o item", "para": "b"}
    assert eventos[2] == ("marca", "pegou", "a")
    assert eventos[4] == ("itens", {"chave": 1}, "b")
    assert sessao.drenar_eventos() == []


def test_marca_que_o_jogador_ja_tinha_nao_gera_evento_nem_aparece_no_relatorio():
    sessao = Sessao(_mini(), Contexto(marcas={"abriu"}, itens={"chave": 1}))
    textos = [o["texto"] for _, o in sessao.opcoes_visiveis()]
    assert textos == ["Pegar o item", "Usar a chave", "Seguir"]
    sessao.escolher(1)  # "Usar a chave" leva ao nó "c", que cria a marca "abriu" (o jogador já a tinha)
    assert sessao.no_atual == "c"
    marcas = [e for e in sessao.drenar_eventos() if e[0] == "marca"]
    assert marcas == [] and sessao.marcas_novas == []


def test_marca_no_no_inicial_vale_desde_o_comeco():
    conversa = _mini()
    conversa["nos"]["a"]["marca"] = "comecou"
    conversa["nos"]["a"]["da_itens"] = {"mochila": 1}
    sessao = Sessao(conversa)
    assert "comecou" in sessao.contexto.marcas and sessao.contexto.itens == {"mochila": 1}
    assert [e[0] for e in sessao.drenar_eventos()] == ["visita", "marca", "itens"]


def test_resumo_inclui_marcas_e_itens():
    sessao = Sessao(_mini())
    sessao.escolher(0)
    resumo = sessao.resumo()
    assert "Marcas novas: pegou" in resumo and "Itens recebidos: chave x1" in resumo


def test_se_todas_as_opcoes_escondidas_a_conversa_termina_sem_travar():
    conversa = _mini()
    conversa["nos"]["b"]["opcoes"] = [{"texto": "Só com marca", "proximo": "a", "se": {"marca": "nunca"}}]
    sessao = Sessao(conversa)
    assert sessao.escolher(0) is False and sessao.encerrada
