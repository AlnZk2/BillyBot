"""
ficha_regras.py - Regras da criação de personagem (nenhuma linha de Discord aqui).

Tudo o que é "pode ou não pode" na ficha mora aqui: nome, idade, termos proibidos
no visual, os 21 pontos de habilidade e a cor aleatória do cargo.
As mensagens de ErroDeFicha já saem prontas para mostrar ao jogador.
"""

import colorsys
import random
import re
import unicodedata
from dataclasses import dataclass, field

# Ordem fixa das habilidades (também são as colunas da tabela `fichas` no banco)
HABILIDADES = ("forca", "percepcao", "resistencia", "carisma", "inteligencia", "agilidade", "sorte")
CORES_PROIBIDAS_PADRAO = ("marrom", "preto", "branco", "laranja")


class ErroDeFicha(ValueError):
    """Problema nos dados da ficha. O texto é mostrado ao jogador."""


def sem_acentos(texto: str) -> str:
    """Minúsculo e sem acento: 'Máscara' -> 'mascara'."""
    decomposto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn").lower()


# ----------------------------------------------------------------------
# Campos de texto
# ----------------------------------------------------------------------
def formatar_nome(texto: str, palavras_min: int = 2, palavras_max: int = 4, tamanho_max: int = 32) -> str:
    """'stefano  sero' -> 'STEFANO SERO'. Vale para o cargo e para o apelido do servidor."""
    limpo = " ".join((texto or "").split())
    if not limpo:
        raise ErroDeFicha("Digite o nome e o sobrenome do personagem.")
    if any(not (c.isalpha() or c in " '-") for c in limpo):
        raise ErroDeFicha("O nome só pode ter letras (sem números, emojis ou símbolos).")
    palavras = limpo.split(" ")
    if not all(any(c.isalpha() for c in p) for p in palavras):
        raise ErroDeFicha("Cada parte do nome precisa ter letras.")
    if len(palavras) < palavras_min:
        raise ErroDeFicha("Informe nome e sobrenome (exemplo: Stefano Sero).")
    if len(palavras) > palavras_max:
        raise ErroDeFicha(f"Use no máximo {palavras_max} palavras no nome.")
    nome = limpo.upper()
    if len(nome) > tamanho_max:
        raise ErroDeFicha(f"O nome pode ter no máximo {tamanho_max} letras (limite do apelido no Discord).")
    return nome


def validar_idade(texto: str, minimo: int = 18, maximo: int = 50) -> int:
    limpo = (texto or "").strip()
    if not (limpo.isascii() and limpo.isdigit()):
        raise ErroDeFicha("A idade precisa ser um número inteiro (exemplo: 30).")
    idade = int(limpo)
    if not minimo <= idade <= maximo:
        raise ErroDeFicha(f"A idade precisa estar entre {minimo} e {maximo} anos.")
    return idade


def validar_texto(texto: str, minimo: int = 0, maximo: int | None = None, obrigatorio: bool = True):
    """Texto livre. Campo opcional vazio vira None (aparece como 'nulo' na ficha)."""
    limpo = (texto or "").strip()
    if not limpo:
        if obrigatorio:
            raise ErroDeFicha("Este campo é obrigatório.")
        return None
    if len(limpo) < minimo:
        raise ErroDeFicha(f"Escreva pelo menos {minimo} caracteres.")
    if maximo and len(limpo) > maximo:
        raise ErroDeFicha(f"Use no máximo {maximo} caracteres.")
    return limpo


def termos_proibidos_em(texto: str, termos_por_grupo: dict) -> list:
    """Procura palavras proibidas (palavra inteira, sem diferenciar acento ou maiúscula).

    Retorna [(grupo, termo)]. 'armadura' NÃO conta como 'arma'.
    """
    alvo = sem_acentos(texto or "")
    achados = []
    for grupo, termos in termos_por_grupo.items():
        for termo in termos:
            if re.search(rf"(?<!\w){re.escape(sem_acentos(termo))}(?!\w)", alvo):
                achados.append((grupo, termo))
    return achados


# ----------------------------------------------------------------------
# Os 21 pontos de habilidade
# ----------------------------------------------------------------------
@dataclass
class SituacaoPontos:
    estado: str          # "ok", "faltam", "passou" ou "incompleto"
    soma: int
    diferenca: int       # quantos pontos faltam ou passaram
    faltando: list = field(default_factory=list)  # habilidades ainda sem valor

    @property
    def pode_enviar(self) -> bool:
        return self.estado == "ok"


def somar(habilidades: dict) -> int:
    return sum(v for v in habilidades.values() if isinstance(v, int))


def situacao_pontos(habilidades: dict, total: int = 21, ids=HABILIDADES) -> SituacaoPontos:
    """Diz se o jogador já pode enviar: todas preenchidas e soma exatamente igual ao total."""
    faltando = [i for i in ids if not habilidades.get(i)]
    soma = somar({i: habilidades.get(i) for i in ids})
    if soma > total:
        return SituacaoPontos("passou", soma, soma - total, faltando)
    if soma < total:
        return SituacaoPontos("faltam", soma, total - soma, faltando)
    if faltando:
        return SituacaoPontos("incompleto", soma, 0, faltando)
    return SituacaoPontos("ok", soma, 0, [])


def preparar_habilidades(habilidades: dict, total=21, minimo=1, maximo=10, ids=HABILIDADES, nomes=None):
    """Confere as habilidades e aplica a regra do mestre.

    - Cada habilidade precisa estar entre `minimo` e `maximo`.
    - Soma ACIMA do total: remove pontos da habilidade que mais tem (empate: a primeira da lista)
      até sobrar exatamente o total.
    - Soma ABAIXO do total: erro (todos os pontos precisam ser usados).

    Retorna (habilidades_finais, removidos) onde removidos = {habilidade: pontos_tirados}.
    """
    nomes = nomes or {}
    final = {}
    for i in ids:
        valor = habilidades.get(i)
        if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
            raise ErroDeFicha(f"{nomes.get(i, i)}: escolha um valor entre {minimo} e {maximo}.")
        final[i] = valor

    removidos = {}
    while sum(final.values()) > total:
        maior = max(ids, key=lambda i: (final[i], -ids.index(i)))
        if final[maior] <= minimo:
            break  # não dá para reduzir mais (não acontece com valores válidos)
        final[maior] -= 1
        removidos[maior] = removidos.get(maior, 0) + 1

    if sum(final.values()) != total:
        raise ErroDeFicha(f"A soma das habilidades precisa ser exatamente {total} (agora: {sum(final.values())}).")
    return final, removidos


# ----------------------------------------------------------------------
# Cor aleatória do cargo
# ----------------------------------------------------------------------
def classificar_cor(r: int, g: int, b: int) -> str:
    """Dá um nome simples à cor, para poder proibir marrom, preto, branco e laranja."""
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    graus = h * 360
    if v < 0.2:
        return "preto"
    if s < 0.15:
        return "branco" if v > 0.8 else "cinza"
    if 12 <= graus < 45 and s >= 0.4:
        return "marrom" if v < 0.65 else "laranja"
    return "outra"


def cor_aleatoria(proibidas=CORES_PROIBIDAS_PADRAO, rng=None) -> int:
    """Sorteia uma cor viva (RGB como número) que não seja nenhuma das proibidas."""
    rng = rng or random
    for _ in range(200):
        r, g, b = colorsys.hsv_to_rgb(rng.random(), rng.uniform(0.55, 1.0), rng.uniform(0.65, 1.0))
        rgb = tuple(round(c * 255) for c in (r, g, b))
        if classificar_cor(*rgb) not in proibidas:
            return (rgb[0] << 16) | (rgb[1] << 8) | rgb[2]
    return 0x3498DB  # azul: nunca deveria chegar aqui
