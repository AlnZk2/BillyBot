"""
template.py - Lê e valida o template da criação de personagem e os estados de humor.

    data/ficha_template.json   as perguntas, as regras e os textos da criação (versão 2.1.1)
    data/estados.json          as variáveis de humor e emoções (preparação da versão 2.2.0)

As PERGUNTAS ficam no JSON (o mestre pode mudar texto, limite e ordem sem mexer no código),
mas os ids dos campos são fixos, porque cada um é uma coluna da tabela `fichas` do banco.
"""

import json
import re

from billybot.core.ficha_regras import CORES_PROIBIDAS_PADRAO, HABILIDADES

IDS_DADOS = ("nome", "idade", "trabalho", "historia", "experiencias", "vicios")
IDS_VISUAL = (
    "cabelo", "caracteristicas_faciais", "caracteristicas_corporais",
    "vestimenta", "acessorios", "tatuagens", "referencias",
)
# Colunas NOT NULL no banco: estes campos não podem ser opcionais
SEMPRE_OBRIGATORIOS = {
    "nome", "idade", "trabalho", "historia", "experiencias",
    "cabelo", "caracteristicas_faciais", "caracteristicas_corporais", "vestimenta",
}
REGRAS_DE_CAMPO = {"nome", "idade", "sem_armas"}
COR_VALIDA = {"marrom", "preto", "branco", "laranja", "cinza"}
PADRAO_ID = re.compile(r"^[a-z0-9_]+$")


def _ler(caminho, rotulo, erros):
    try:
        with open(caminho, encoding="utf-8-sig") as arquivo:
            return json.load(arquivo)
    except json.JSONDecodeError as erro:
        erros.append(f"[{rotulo}] JSON inválido na linha {erro.lineno}, coluna {erro.colno}: {erro.msg}")
    except OSError as erro:
        erros.append(f"[{rotulo}] não consegui abrir o arquivo: {erro}")
    return None


def validar_template(t) -> list:
    """Retorna a lista de erros do template (vazia = tudo certo)."""
    erros = []

    def erro(msg):
        erros.append(f"[ficha_template.json] {msg}")

    if not isinstance(t, dict):
        return ["[ficha_template.json] precisa ser um objeto JSON."]

    painel = t.get("painel")
    if not isinstance(painel, dict) or not all(isinstance(painel.get(k), str) and painel[k].strip() for k in ("titulo", "texto", "botao")):
        erro("'painel' precisa ter 'titulo', 'texto' e 'botao' (textos).")
    elif len(painel["botao"]) > 80:
        erro("o 'botao' do painel passa de 80 caracteres.")

    regras = t.get("regras")
    if not isinstance(regras, dict):
        erro("falta o bloco 'regras'.")
        regras = {}
    for chave in ("idade_min", "idade_max", "nome_palavras_min", "nome_palavras_max"):
        if isinstance(regras.get(chave), bool) or not isinstance(regras.get(chave), int):
            erro(f"'regras.{chave}' precisa ser um número inteiro.")
    if isinstance(regras.get("idade_min"), int) and isinstance(regras.get("idade_max"), int) and regras["idade_min"] > regras["idade_max"]:
        erro("'regras.idade_min' não pode ser maior que 'idade_max'.")
    termos = regras.get("termos_proibidos")
    if not isinstance(termos, dict) or not all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in termos.values()):
        erro("'regras.termos_proibidos' precisa ser um objeto {grupo: [palavras]}.")
    cores = regras.get("cores_proibidas")
    if not isinstance(cores, list) or any(c not in COR_VALIDA for c in cores):
        erro(f"'regras.cores_proibidas' precisa ser uma lista com nomes de {sorted(COR_VALIDA)}.")

    etapas = t.get("etapas")
    if not isinstance(etapas, dict):
        erro("falta o bloco 'etapas'.")
        return erros

    for etapa, ids_esperados in (("dados", IDS_DADOS), ("visual", IDS_VISUAL)):
        cfg = etapas.get(etapa)
        if not isinstance(cfg, dict) or not isinstance(cfg.get("campos"), list):
            erro(f"'etapas.{etapa}' precisa de 'titulo', 'texto' e a lista 'campos'.")
            continue
        for chave in ("titulo", "texto"):
            if not isinstance(cfg.get(chave), str) or not cfg[chave].strip():
                erro(f"'etapas.{etapa}.{chave}' precisa ser um texto.")
        ids = [c.get("id") for c in cfg["campos"] if isinstance(c, dict)]
        if sorted(ids, key=str) != sorted(ids_esperados):
            erro(f"'etapas.{etapa}.campos' precisa ter exatamente os ids: {', '.join(ids_esperados)}.")
        grupos = {}
        for campo in cfg["campos"]:
            if not isinstance(campo, dict):
                continue
            cid = campo.get("id", "?")
            local = f"etapas.{etapa}.{cid}"
            if not isinstance(campo.get("rotulo"), str) or not 0 < len(campo["rotulo"]) <= 45:
                erro(f"'{local}.rotulo' precisa ter de 1 a 45 caracteres (limite do Discord).")
            if campo.get("tipo") not in ("curto", "longo"):
                erro(f"'{local}.tipo' precisa ser 'curto' ou 'longo'.")
            if not isinstance(campo.get("max"), int) or not 1 <= campo["max"] <= 4000:
                erro(f"'{local}.max' precisa ser um inteiro de 1 a 4000.")
            elif campo.get("tipo") == "curto" and campo["max"] > 400:
                erro(f"'{local}.max' de um campo curto vai até 400.")
            if cid in SEMPRE_OBRIGATORIOS and campo.get("obrigatorio", True) is not True:
                erro(f"'{local}' não pode ser opcional (é obrigatório no banco de dados).")
            if campo.get("regra") is not None and campo["regra"] not in REGRAS_DE_CAMPO:
                erro(f"'{local}.regra' desconhecida (use {', '.join(sorted(REGRAS_DE_CAMPO))}).")
            if isinstance(campo.get("placeholder"), str) and len(campo["placeholder"]) > 100:
                erro(f"'{local}.placeholder' passa de 100 caracteres.")
            grupos.setdefault(campo.get("grupo", 1), []).append(cid)
        for grupo, lista in grupos.items():
            if grupo not in (1, 2):
                erro(f"'etapas.{etapa}': 'grupo' precisa ser 1 ou 2.")
            elif len(lista) > 5:
                erro(f"'etapas.{etapa}': o grupo {grupo} tem {len(lista)} campos, e um formulário do Discord aceita até 5.")
        if 1 not in grupos:
            erro(f"'etapas.{etapa}' precisa de campos no grupo 1.")

    hab = etapas.get("habilidades")
    if not isinstance(hab, dict):
        erro("falta 'etapas.habilidades'.")
        return erros
    for chave in ("pontos_totais", "minimo", "maximo"):
        if isinstance(hab.get(chave), bool) or not isinstance(hab.get(chave), int):
            erro(f"'etapas.habilidades.{chave}' precisa ser um número inteiro.")
    if all(isinstance(hab.get(k), int) for k in ("pontos_totais", "minimo", "maximo")):
        n = len(HABILIDADES)
        if not 1 <= hab["minimo"] <= hab["maximo"] <= 25:
            erro("'etapas.habilidades': use 1 <= minimo <= maximo <= 25 (limite do menu do Discord).")
        elif not n * hab["minimo"] <= hab["pontos_totais"] <= n * hab["maximo"]:
            erro(f"'etapas.habilidades.pontos_totais' é impossível: com {n} habilidades, precisa estar entre "
                 f"{n * hab['minimo']} e {n * hab['maximo']}.")
    lista = hab.get("lista")
    if not isinstance(lista, list) or [h.get("id") for h in lista if isinstance(h, dict)] != list(HABILIDADES):
        erro(f"'etapas.habilidades.lista' precisa ter, nesta ordem, os ids: {', '.join(HABILIDADES)}.")
    else:
        for h in lista:
            if not isinstance(h.get("nome"), str) or not h["nome"].strip():
                erro(f"habilidade '{h['id']}': falta o 'nome'.")
            if not isinstance(h.get("descricao"), str) or len(h["descricao"]) > 100:
                erro(f"habilidade '{h['id']}': 'descricao' precisa ser um texto de até 100 caracteres.")
    return erros


def validar_estados(estados) -> list:
    erros = []
    if not isinstance(estados, dict):
        return ["[estados.json] precisa ser um objeto com as variáveis."]
    for chave, e in estados.items():
        if chave.startswith("$"):
            continue
        if not PADRAO_ID.match(chave):
            erros.append(f"[estados.json] o id '{chave}' deve ter só letras minúsculas, números e _.")
            continue
        if not isinstance(e, dict) or not isinstance(e.get("nome"), str) or not e["nome"].strip():
            erros.append(f"[estados.json] '{chave}' precisa do campo de texto 'nome'.")
            continue
        numeros = [e.get(k) for k in ("minimo", "maximo", "inicial")]
        if any(isinstance(n, bool) or not isinstance(n, int) for n in numeros):
            erros.append(f"[estados.json] '{chave}' precisa de 'minimo', 'maximo' e 'inicial' (números inteiros).")
        elif not e["minimo"] <= e["inicial"] <= e["maximo"]:
            erros.append(f"[estados.json] '{chave}': 'inicial' precisa estar entre 'minimo' e 'maximo'.")
    return erros


def carregar_template(caminho, erros: list) -> dict:
    if not caminho.is_file():
        erros.append("[ficha_template.json] arquivo não encontrado na pasta data/.")
        return {}
    bruto = _ler(caminho, "ficha_template.json", erros)
    if bruto is None:
        return {}
    problemas = validar_template(bruto)
    erros.extend(problemas)
    return {} if problemas else bruto


def carregar_estados(caminho, erros: list) -> dict:
    """data/estados.json é opcional. Sem ele, não há variáveis de humor."""
    if not caminho.is_file():
        return {}
    bruto = _ler(caminho, "estados.json", erros)
    if bruto is None:
        return {}
    problemas = validar_estados(bruto)
    erros.extend(problemas)
    return {} if problemas else {k: v for k, v in bruto.items() if not k.startswith("$")}


def campos_do_grupo(template: dict, etapa: str, grupo: int) -> list:
    return [c for c in template["etapas"][etapa]["campos"] if c.get("grupo", 1) == grupo]


def termos_padrao() -> tuple:
    return CORES_PROIBIDAS_PADRAO
