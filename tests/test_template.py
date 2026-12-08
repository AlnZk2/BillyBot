import copy
import json
import shutil

import jsonschema
import pytest

from billybot.config import RAIZ
from billybot.core.carregador import Catalogo
from billybot.core.template import carregar_estados, validar_estados, validar_template


@pytest.fixture
def template():
    with open(RAIZ / "data" / "ficha_template.json", encoding="utf-8") as f:
        return json.load(f)


def _erros(template):
    return validar_template(template)


def test_template_real_e_valido(template):
    assert _erros(template) == []


def test_template_e_estados_seguem_os_esquemas_json(template):
    esquema = json.loads((RAIZ / "data/schema/ficha_template.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(template, esquema)
    esquema_estados = json.loads((RAIZ / "data/schema/estados.schema.json").read_text(encoding="utf-8"))
    estados = json.loads((RAIZ / "data/estados.json").read_text(encoding="utf-8"))
    jsonschema.validate(estados, esquema_estados)


def test_regras_do_mestre_estao_no_template(template):
    regras = template["regras"]
    assert (regras["idade_min"], regras["idade_max"]) == (18, 50)
    assert set(regras["cores_proibidas"]) == {"marrom", "preto", "branco", "laranja"}
    assert "armas" in regras["termos_proibidos"] and "máscara de gás" in regras["termos_proibidos"]
    hab = template["etapas"]["habilidades"]
    assert (hab["pontos_totais"], hab["minimo"], hab["maximo"]) == (21, 1, 10)
    assert [h["nome"] for h in hab["lista"]] == [
        "Força", "Percepção", "Resistência", "Carisma", "Inteligência", "Agilidade", "Sorte"]


def test_o_painel_tem_o_texto_e_o_botao_pedidos(template):
    assert template["painel"]["botao"] == "Crie seu personagem"
    assert "Deverá ser humano" in template["painel"]["texto"]
    assert "Idade mínima é 18 e máxima 50" in template["painel"]["texto"]


def test_formularios_cabem_nos_limites_do_discord(template):
    for etapa in ("dados", "visual"):
        grupos = {}
        for campo in template["etapas"][etapa]["campos"]:
            assert len(campo["rotulo"]) <= 45
            grupos.setdefault(campo.get("grupo", 1), []).append(campo)
        assert all(len(campos) <= 5 for campos in grupos.values())


def test_campos_opcionais_sao_os_pedidos(template):
    opcionais = {c["id"] for e in ("dados", "visual") for c in template["etapas"][e]["campos"] if not c.get("obrigatorio", True)}
    assert opcionais == {"vicios", "acessorios", "tatuagens", "referencias"}


def _alterar(template, caminho_e_valor):
    novo = copy.deepcopy(template)
    alvo = novo
    *caminho, ultimo = caminho_e_valor[0]
    for parte in caminho:
        alvo = alvo[parte]
    alvo[ultimo] = caminho_e_valor[1]
    return novo


@pytest.mark.parametrize("mudanca, trecho", [
    ((["etapas", "dados", "campos", 0, "rotulo"], "x" * 46), "rotulo"),
    ((["etapas", "dados", "campos", 0, "tipo"], "enorme"), "tipo"),
    ((["etapas", "dados", "campos", 0, "max"], 5000), "max"),
    ((["etapas", "dados", "campos", 0, "regra"], "magica"), "regra"),
    ((["etapas", "dados", "campos", 0, "obrigatorio"], False), "não pode ser opcional"),
    ((["etapas", "visual", "campos", 0, "obrigatorio"], False), "não pode ser opcional"),
    ((["regras", "idade_min"], 60), "idade_min"),
    ((["regras", "idade_max"], "cinquenta"), "idade_max"),
    ((["regras", "cores_proibidas"], ["azul-bebe"]), "cores_proibidas"),
    ((["regras", "termos_proibidos"], ["pistola"]), "termos_proibidos"),
    ((["etapas", "habilidades", "pontos_totais"], 99), "impossível"),
    ((["etapas", "habilidades", "minimo"], 0), "minimo"),
    ((["etapas", "habilidades", "maximo"], 30), "maximo"),
    ((["etapas", "habilidades", "lista", 0, "descricao"], "x" * 101), "descricao"),
    ((["painel", "botao"], ""), "painel"),
])
def test_template_invalido_e_explicado(template, mudanca, trecho):
    erros = _erros(_alterar(template, mudanca))
    assert any(trecho in e for e in erros), erros


def test_grupo_com_mais_de_5_campos_e_erro(template):
    novo = copy.deepcopy(template)
    for campo in novo["etapas"]["visual"]["campos"]:
        campo["grupo"] = 1  # 7 campos no mesmo formulário
    assert any("até 5" in e for e in _erros(novo))


def test_ids_dos_campos_sao_fixos_porque_viram_colunas_do_banco(template):
    novo = copy.deepcopy(template)
    novo["etapas"]["dados"]["campos"][0]["id"] = "apelido"
    assert any("exatamente os ids" in e for e in _erros(novo))
    novo = copy.deepcopy(template)
    novo["etapas"]["habilidades"]["lista"].reverse()
    assert any("nesta ordem" in e for e in _erros(novo))


def test_estados_validos_e_invalidos():
    bons = {"medo": {"nome": "Medo", "minimo": 0, "maximo": 100, "inicial": 0}}
    assert validar_estados(bons) == []
    assert any("Medo Alto" in e for e in validar_estados({"Medo Alto": bons["medo"]}))
    assert any("'nome'" in e for e in validar_estados({"medo": {"minimo": 0, "maximo": 1, "inicial": 0}}))
    assert any("entre 'minimo' e 'maximo'" in e for e in validar_estados({"medo": {"nome": "M", "minimo": 0, "maximo": 10, "inicial": 50}}))
    assert any("números inteiros" in e for e in validar_estados({"medo": {"nome": "M", "minimo": 0, "maximo": "dez", "inicial": 0}}))


def test_estados_de_exemplo_sao_os_da_versao_2_2_0(catalogo):
    assert list(catalogo.estados) == ["medo", "confianca", "contaminacao_fungica"]
    assert catalogo.estados["confianca"]["inicial"] == 50 and catalogo.estados["medo"]["inicial"] == 0


def test_estados_json_e_opcional(tmp_path):
    erros = []
    assert carregar_estados(tmp_path / "nao_existe.json", erros) == {} and erros == []


def test_catalogo_traz_template_e_estados(catalogo):
    assert catalogo.erros == [] and catalogo.avisos == []
    assert catalogo.template["painel"]["botao"] == "Crie seu personagem"


def test_template_ausente_ou_quebrado_impede_de_ligar(tmp_path):
    dados = tmp_path / "data"
    shutil.copytree(RAIZ / "data", dados)
    (dados / "ficha_template.json").unlink()
    assert any("ficha_template.json" in e for e in Catalogo.carregar(dados).erros)
    (dados / "ficha_template.json").write_text('{"painel": ', encoding="utf-8")
    assert any("linha" in e and "coluna" in e for e in Catalogo.carregar(dados).erros)


def test_ids_novos_de_comando_sao_reservados(tmp_path):
    dados = tmp_path / "data"
    shutil.copytree(RAIZ / "data", dados)
    base = json.loads((dados / "npcs" / "stefano.json").read_text(encoding="utf-8"))
    for reservado in ("liberar_criacao", "fechar_criacao", "refazer"):
        base["id"] = reservado
        (dados / "npcs" / f"{reservado}.json").write_text(json.dumps(base), encoding="utf-8")
    erros = Catalogo.carregar(dados).erros
    assert sum("já é um comando" in e for e in erros) == 3
