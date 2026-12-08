"""Objetos de mentira e atalhos usados nos testes (nada aqui fala com o Discord de verdade)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from billybot.bot import BillyBot

JOGADOR = SimpleNamespace(display_name="Alan", id=1)
OUTRO = SimpleNamespace(display_name="Bia", id=2)


def novo_jogador(discord_id, nome):
    return SimpleNamespace(display_name=nome, id=discord_id)


def ctx_falso(canal_id=5):
    canal = SimpleNamespace(id=canal_id, send=AsyncMock(return_value=SimpleNamespace()), mention="#canal")
    ctx = SimpleNamespace(channel=canal, send=AsyncMock(), author=SimpleNamespace(id=999, mention="@mestre", display_name="Mestre"))
    return ctx, canal


async def bot_pronto(settings, catalogo):
    bot = BillyBot(settings, catalogo)
    await bot.setup_hook()  # cria o banco e carrega os cogs
    return bot


def interacao(usuario=JOGADOR):
    return SimpleNamespace(
        user=usuario,
        response=SimpleNamespace(edit_message=AsyncMock(), send_message=AsyncMock()),
    )


async def clicar(view, trecho, usuario=JOGADOR):
    """Clica no botão cujo texto contém 'trecho'."""
    for botao in view.children:
        if trecho in botao.label:
            return await view.escolher(interacao(usuario), botao.indice)
    raise AssertionError(f"não há botão com '{trecho}'. Botões: {[b.label for b in view.children]}")


def rotulos(view):
    return [botao.label for botao in view.children]


def embed_enviado(canal_ou_ctx):
    return canal_ou_ctx.send.await_args.kwargs["embed"]


# ====================================================================== versão 2.1.1: servidor, cargos e criação
import discord


def erro_http(classe=discord.Forbidden, mensagem="sem permissão"):
    return classe(SimpleNamespace(status=403, reason="Forbidden"), mensagem)


class CargoFalso:
    _contador = 1000

    def __init__(self, nome, cor=0, gerenciado=False):
        CargoFalso._contador += 1
        self.id = CargoFalso._contador
        self.name = nome
        self.colour = SimpleNamespace(value=cor)
        self.managed = gerenciado
        self.mention = f"<@&{self.id}>"
        self.apagado = False

    async def delete(self, reason=None):
        self.apagado = True


class ServidorFalso:
    def __init__(self, guild_id=1, cargos=None):
        self.id = guild_id
        self.roles = list(cargos or [])
        self.falha_ao_criar = None

    async def create_role(self, name, colour, reason=None):
        if self.falha_ao_criar:
            raise self.falha_ao_criar
        cargo = CargoFalso(name, colour.value)
        self.roles.append(cargo)
        return cargo

    def get_role(self, cargo_id):
        return next((c for c in self.roles if c.id == cargo_id), None)


class MembroFalso:
    def __init__(self, discord_id, nome="Alan", guild=None, cargos=None, bot=False):
        self.id = discord_id
        self.display_name = nome
        self.guild = guild
        self.roles = list(cargos or [])
        self.bot = bot
        self.nick = None
        self.mention = f"<@{discord_id}>"
        self.falhas = {}  # {"add_roles": erro, "remove_roles": erro, "edit": erro}

    def _checar(self, operacao):
        if operacao in self.falhas:
            raise self.falhas[operacao]

    async def add_roles(self, *cargos, reason=None):
        self._checar("add_roles")
        self.roles += [c for c in cargos if c not in self.roles]

    async def remove_roles(self, *cargos, reason=None):
        self._checar("remove_roles")
        self.roles = [c for c in self.roles if c not in cargos]

    async def edit(self, nick=None, reason=None):
        self._checar("edit")
        self.nick = nick


def interacao_com_servidor(membro, guild):
    """Interação completa de um jogador: botões, formulários e edição da resposta original."""
    return SimpleNamespace(
        user=membro,
        guild=guild,
        response=SimpleNamespace(
            edit_message=AsyncMock(), send_message=AsyncMock(), send_modal=AsyncMock(), defer=AsyncMock()
        ),
        edit_original_response=AsyncMock(),
    )


DADOS_OK = {
    "nome": "stefano  sero", "idade": "30", "trabalho": "Mecânico",
    "historia": "Nasci no sul e corri para o abrigo quando o alarme tocou.",
    "experiencias": "Consertei carros e geradores por dez anos.",
}
VISUAL_OK = {
    "cabelo": "Castanho escuro e curto", "caracteristicas_faciais": "Barba por fazer e olhos cansados",
    "caracteristicas_corporais": "Alto e magro", "vestimenta": "Jaqueta preta e camiseta cinza",
}
HABILIDADES_OK = {  # soma 21
    "forca": 3, "percepcao": 3, "resistencia": 3, "carisma": 3, "inteligencia": 3, "agilidade": 3, "sorte": 3,
}


async def preencher_modal(painel, etapa, grupo, textos, usuario):
    """Abre o formulário (grupo) e 'digita' os textos, como o jogador faria."""
    from billybot.ui.criacao import CamposModal
    modal = CamposModal(painel, etapa, grupo)
    for campo_id, texto in textos.items():
        modal.entradas[campo_id]._value = texto
    inter = interacao_com_servidor(usuario, None)
    await modal.on_submit(inter)
    return inter


def botao_por_texto(view, trecho):
    for item in view.children:
        if isinstance(item, discord.ui.Button) and trecho in (item.label or ""):
            return item
    raise AssertionError(f"sem botão '{trecho}': {[getattr(i, 'label', type(i).__name__) for i in view.children]}")


async def escolher_no_menu(select, valor, usuario):
    select._values = [valor]
    inter = interacao_com_servidor(usuario, None)
    await select.callback(inter)
    return inter


async def dar_pontos(painel, pontos, usuario):
    """Define as habilidades pelos dois menus, na ordem da tabela."""
    from billybot.ui.criacao import SelectHabilidade, SelectValor
    for habilidade, valor in pontos.items():
        select_h = next(i for i in painel.children if isinstance(i, SelectHabilidade))
        await escolher_no_menu(select_h, habilidade, usuario)
        select_v = next(i for i in painel.children if isinstance(i, SelectValor))
        await escolher_no_menu(select_v, str(valor), usuario)


async def preencher_tudo(painel, usuario, dados=None, visual=None, pontos=None):
    """Passa pelos 3 passos como um jogador que acerta tudo de primeira."""
    await preencher_modal(painel, "dados", 1, dados or DADOS_OK, usuario)
    await botao_por_texto(painel, "humano").callback(interacao_com_servidor(usuario, None))
    await botao_por_texto(painel, "Continuar").callback(interacao_com_servidor(usuario, None))
    await preencher_modal(painel, "visual", 1, visual or VISUAL_OK, usuario)
    await botao_por_texto(painel, "Continuar").callback(interacao_com_servidor(usuario, None))
    await dar_pontos(painel, pontos or HABILIDADES_OK, usuario)
