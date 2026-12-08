import random

import pytest

from billybot.core.ficha_regras import (
    HABILIDADES,
    ErroDeFicha,
    classificar_cor,
    cor_aleatoria,
    formatar_nome,
    preparar_habilidades,
    situacao_pontos,
    termos_proibidos_em,
    validar_idade,
    validar_texto,
)


# ------------------------------------------------------------------ nome
@pytest.mark.parametrize("entrada, esperado", [
    ("Stefano Sero", "STEFANO SERO"),
    ("  stefano    sero ", "STEFANO SERO"),
    ("maria da silva", "MARIA DA SILVA"),
    ("João D'Ávila", "JOÃO D'ÁVILA"),
    ("Ana-Clara Souza", "ANA-CLARA SOUZA"),
])
def test_nome_vira_maiusculo_sem_espacos_sobrando(entrada, esperado):
    assert formatar_nome(entrada) == esperado


@pytest.mark.parametrize("entrada, trecho", [
    ("", "Digite o nome"),
    ("Stefano", "nome e sobrenome"),
    ("Stefano Sero 2", "só pode ter letras"),
    ("Stefano 🤖", "só pode ter letras"),
    ("Stefano @everyone", "só pode ter letras"),
    ("A - B", "Cada parte"),
    ("um dois tres quatro cinco", "no máximo 4 palavras"),
    ("Maximiliano Alexandrino Montenegro Silva", "no máximo 32 letras"),
])
def test_nome_invalido(entrada, trecho):
    with pytest.raises(ErroDeFicha, match=trecho):
        formatar_nome(entrada)


def test_nome_respeita_o_limite_de_32_letras_do_apelido():
    assert len(formatar_nome("a" * 15 + " " + "b" * 16)) == 32
    with pytest.raises(ErroDeFicha):
        formatar_nome("a" * 16 + " " + "b" * 16)


# ------------------------------------------------------------------ idade
@pytest.mark.parametrize("texto, idade", [("18", 18), ("30", 30), (" 50 ", 50)])
def test_idade_valida(texto, idade):
    assert validar_idade(texto) == idade


@pytest.mark.parametrize("texto, trecho", [
    ("17", "entre 18 e 50"), ("51", "entre 18 e 50"), ("0", "entre 18 e 50"),
    ("trinta", "número inteiro"), ("30.5", "número inteiro"), ("-20", "número inteiro"), ("", "número inteiro"),
])
def test_idade_invalida(texto, trecho):
    with pytest.raises(ErroDeFicha, match=trecho):
        validar_idade(texto)


def test_limites_de_idade_vem_do_template():
    assert validar_idade("60", 18, 70) == 60
    with pytest.raises(ErroDeFicha):
        validar_idade("30", 40, 70)


# ------------------------------------------------------------------ texto livre
def test_texto_obrigatorio_e_opcional():
    assert validar_texto("  Mecânico ", 2, 60) == "Mecânico"
    with pytest.raises(ErroDeFicha, match="obrigatório"):
        validar_texto("   ", obrigatorio=True)
    assert validar_texto("   ", obrigatorio=False) is None  # aparece como "nulo" na ficha
    assert validar_texto("", obrigatorio=False) is None
    with pytest.raises(ErroDeFicha, match="pelo menos 20"):
        validar_texto("curto", minimo=20)
    with pytest.raises(ErroDeFicha, match="no máximo 5"):
        validar_texto("passou do limite", maximo=5)


# ------------------------------------------------------------------ armas e máscaras de gás
TERMOS = {
    "armas": ["arma", "armas", "pistola", "faca", "espada", "rifle"],
    "máscara de gás": ["mascara de gas", "mascara antigas"],
}


@pytest.mark.parametrize("texto, grupo", [
    ("Carrega uma pistola na cintura", "armas"),
    ("Tem uma ARMA escondida", "armas"),
    ("Usa uma máscara de gás velha", "máscara de gás"),
    ("USA UMA MASCARA DE GAS", "máscara de gás"),
    ("Com uma faca no cinto.", "armas"),
    ("(rifle) nas costas", "armas"),
])
def test_termos_proibidos_sao_encontrados(texto, grupo):
    assert termos_proibidos_em(texto, TERMOS)[0][0] == grupo


@pytest.mark.parametrize("texto", [
    "Armadura de couro e capacete",      # 'armadura' não é 'arma'
    "Desarmado e sorridente",            # 'desarmado' não é 'arma'
    "Cabelo castanho e olhos verdes",
    "Camiseta preta e jaqueta",
    "Usa óculos e lenço no pescoço",
    "Faculdade de engenharia",           # 'faca' não aparece como palavra
])
def test_textos_inocentes_passam(texto):
    assert termos_proibidos_em(texto, TERMOS) == []


# ------------------------------------------------------------------ 21 pontos
def _hab(*valores):
    return dict(zip(HABILIDADES, valores))


def test_situacao_dos_pontos():
    ok = situacao_pontos(_hab(3, 3, 3, 3, 3, 3, 3))
    assert (ok.estado, ok.soma, ok.pode_enviar) == ("ok", 21, True)

    faltam = situacao_pontos(_hab(3, 3, 3, 3, 3, 3, None))
    assert (faltam.estado, faltam.soma, faltam.diferenca, faltam.faltando) == ("faltam", 18, 3, ["sorte"])
    assert not faltam.pode_enviar

    passou = situacao_pontos(_hab(5, 5, 5, 5, 5, 1, 1))
    assert (passou.estado, passou.diferenca) == ("passou", 6)

    incompleto = situacao_pontos(_hab(7, 7, 7, None, None, None, None))
    assert incompleto.estado == "incompleto" and incompleto.faltando == ["carisma", "inteligencia", "agilidade", "sorte"]

    vazio = situacao_pontos({})
    assert vazio.estado == "faltam" and vazio.soma == 0 and len(vazio.faltando) == 7


def test_preparar_habilidades_aceita_exatamente_21():
    final, removidos = preparar_habilidades(_hab(3, 3, 3, 3, 3, 3, 3))
    assert sum(final.values()) == 21 and removidos == {}


def test_acima_de_21_o_bot_remove_da_habilidade_que_mais_tem():
    # 25 pontos: o mestre tira 4, sempre da maior (aqui, Força)
    final, removidos = preparar_habilidades(_hab(10, 3, 3, 3, 2, 2, 2))
    assert sum(final.values()) == 21
    assert final["forca"] == 6 and removidos == {"forca": 4}


def test_remocao_passa_para_a_proxima_maior_quando_empata():
    # 25 pontos, duas maiores iguais: tira da primeira, depois a outra passa a ser a maior
    final, removidos = preparar_habilidades(_hab(8, 8, 3, 2, 2, 1, 1))
    assert sum(final.values()) == 21
    assert removidos == {"forca": 2, "percepcao": 2} and final["forca"] == final["percepcao"] == 6


def test_remocao_nunca_deixa_uma_habilidade_abaixo_do_minimo():
    final, _ = preparar_habilidades(_hab(10, 10, 10, 1, 1, 1, 1))
    assert all(v >= 1 for v in final.values()) and sum(final.values()) == 21


def test_abaixo_de_21_e_erro():
    with pytest.raises(ErroDeFicha, match="exatamente 21"):
        preparar_habilidades(_hab(2, 2, 2, 2, 2, 2, 2))


@pytest.mark.parametrize("valores", [
    _hab(0, 3, 3, 3, 3, 3, 6),     # abaixo do mínimo
    _hab(11, 2, 2, 2, 2, 1, 1),    # acima do máximo
    _hab(3, 3, 3, 3, 3, 3, None),  # sem valor
    _hab(3, 3, 3, 3, 3, 3, "3"),   # texto
    _hab(3, 3, 3, 3, 3, 3, True),  # booleano não vale como número
])
def test_habilidade_fora_dos_limites_e_erro(valores):
    with pytest.raises(ErroDeFicha, match="escolha um valor entre 1 e 10"):
        preparar_habilidades(valores)


def test_nome_da_habilidade_aparece_no_erro():
    with pytest.raises(ErroDeFicha, match="Força"):
        preparar_habilidades(_hab(0, 3, 3, 3, 3, 3, 6), nomes={"forca": "Força"})


# ------------------------------------------------------------------ cores
@pytest.mark.parametrize("rgb, nome", [
    ((255, 128, 0), "laranja"), ((255, 165, 0), "laranja"), ((139, 69, 19), "marrom"), ((101, 67, 33), "marrom"),
    ((0, 0, 0), "preto"), ((20, 20, 20), "preto"), ((255, 255, 255), "branco"), ((245, 245, 245), "branco"),
    ((128, 128, 128), "cinza"), ((255, 0, 0), "outra"), ((0, 160, 255), "outra"), ((130, 0, 200), "outra"),
])
def test_classificar_cor(rgb, nome):
    assert classificar_cor(*rgb) == nome


def test_cor_aleatoria_nunca_e_marrom_preto_branco_ou_laranja():
    rng = random.Random(2057)
    for _ in range(5000):
        cor = cor_aleatoria(rng=rng)
        r, g, b = (cor >> 16) & 255, (cor >> 8) & 255, cor & 255
        assert classificar_cor(r, g, b) not in ("marrom", "preto", "branco", "laranja"), (r, g, b)


def test_cor_aleatoria_varia_bastante():
    rng = random.Random(1)
    cores = {cor_aleatoria(rng=rng) for _ in range(300)}
    assert len(cores) > 250
    faixas = {round(__import__("colorsys").rgb_to_hsv(c >> 16 & 255, c >> 8 & 255, c & 255)[0] * 12) % 12 for c in cores}
    assert len(faixas) >= 8  # passa por várias partes do círculo de cores


def test_cor_aleatoria_respeita_a_lista_do_template():
    rng = random.Random(3)
    # com a lista padrão, laranja nunca sai; se o template liberar o laranja, ele passa a sair
    so_preto = {classificar_cor((c >> 16) & 255, (c >> 8) & 255, c & 255)
                for c in (cor_aleatoria(proibidas=("preto",), rng=rng) for _ in range(3000))}
    assert "laranja" in so_preto
    # e o contrário: proibindo "outra", só sobram os tons de laranja
    cor = cor_aleatoria(proibidas=("outra",), rng=random.Random(5))
    assert classificar_cor((cor >> 16) & 255, (cor >> 8) & 255, cor & 255) != "outra"
