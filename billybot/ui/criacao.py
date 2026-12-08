"""
criacao.py - O painel "Crie seu personagem" e o passo a passo da criação (versão 2.1.1).

    PainelCriacaoView   o botão fixo do canal de criação (continua funcionando depois de reiniciar o bot)
    CriacaoView         o passo a passo, só para o jogador: 1) dados  2) visual  3) habilidades
    CamposModal         os formulários (caixas de texto) de cada passo
    validar_campo       a regra de cada campo (nome, idade, texto, "sem armas")

As perguntas, os limites e os textos vêm de data/ficha_template.json.
"""

import logging

import discord

from billybot.core import ficha_regras as regras
from billybot.core.ficha_regras import ErroDeFicha, situacao_pontos
from billybot.core.template import campos_do_grupo
from billybot.services.criacao import ErroDeEnvio

log = logging.getLogger("billybot.criacao")

ID_BOTAO_PAINEL = "billybot:criar_ficha"


def validar_campo(campo: dict, texto: str, regras_cfg: dict):
    """Aplica a regra do campo. Retorna o valor limpo (ou None, se for opcional e vazio)."""
    regra = campo.get("regra")
    if regra == "nome":
        return regras.formatar_nome(
            texto, regras_cfg["nome_palavras_min"], regras_cfg["nome_palavras_max"], campo["max"]
        )
    if regra == "idade":
        return regras.validar_idade(texto, regras_cfg["idade_min"], regras_cfg["idade_max"])

    valor = regras.validar_texto(texto, campo.get("min", 0), campo["max"], campo.get("obrigatorio", True))
    if regra == "sem_armas" and valor:
        achados = regras.termos_proibidos_em(valor, regras_cfg["termos_proibidos"])
        if achados:
            grupo, termo = achados[0]
            raise ErroDeFicha(f'Não vale citar {grupo} ("{termo}"). Reescreva sem isso.')
    return valor


# ----------------------------------------------------------------------
# O painel do canal de criação
# ----------------------------------------------------------------------
class PainelCriacaoView(discord.ui.View):
    """O botão "Crie seu personagem". timeout=None + custom_id fixo = continua valendo após reiniciar."""

    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        botao = discord.ui.Button(
            label=bot.catalogo.template["painel"]["botao"],
            style=discord.ButtonStyle.success,
            emoji="🧬",
            custom_id=ID_BOTAO_PAINEL,
        )
        botao.callback = self._clicou
        self.add_item(botao)

    async def _clicou(self, interaction: discord.Interaction):
        await iniciar_criacao(self.bot, interaction)


async def iniciar_criacao(bot, interaction: discord.Interaction):
    """Abre o passo a passo (mensagem privada) ou avisa que o jogador já tem ficha."""
    embeds = bot.embeds
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=embeds.erro("Só no servidor", "Use o painel dentro do servidor do RPG."), ephemeral=True
        )
        return
    if await bot.fichas.obter(interaction.user.id):
        await interaction.response.send_message(
            embed=embeds.info(
                "Você já tem uma ficha",
                "Use `/sheet` para vê-la. Se precisar refazer, peça ao mestre.",
            ),
            ephemeral=True,
        )
        return
    view = CriacaoView(bot, interaction.user)
    await interaction.response.send_message(embed=view.embed(), view=view, ephemeral=True)


# ----------------------------------------------------------------------
# Formulários (modais)
# ----------------------------------------------------------------------
class CamposModal(discord.ui.Modal):
    """Um formulário do Discord com até 5 caixas de texto (um 'grupo' do template)."""

    def __init__(self, painel: "CriacaoView", etapa: str, grupo: int):
        cfg = painel.template["etapas"][etapa]
        grupos = {c.get("grupo", 1) for c in cfg["campos"]}
        sufixo = f" ({grupo}/{len(grupos)})" if len(grupos) > 1 else ""
        super().__init__(title=f"{cfg['titulo']}{sufixo}"[:45], timeout=900)
        self.painel = painel
        self.campos = campos_do_grupo(painel.template, etapa, grupo)
        self.entradas = {}
        for campo in self.campos:
            obrigatorio = campo.get("obrigatorio", True)
            entrada = discord.ui.TextInput(
                label=campo["rotulo"],
                style=discord.TextStyle.paragraph if campo["tipo"] == "longo" else discord.TextStyle.short,
                required=obrigatorio,
                min_length=campo.get("min") if obrigatorio else None,
                max_length=campo["max"],
                placeholder=campo.get("placeholder"),
                default=painel.brutos.get(campo["id"]),
            )
            self.entradas[campo["id"]] = entrada
            self.add_item(entrada)

    async def on_submit(self, interaction: discord.Interaction):
        painel = self.painel
        problemas = []
        for campo in self.campos:
            texto = self.entradas[campo["id"]].value
            painel.brutos[campo["id"]] = texto  # guarda o que foi digitado para preencher de novo
            try:
                painel.valores[campo["id"]] = validar_campo(campo, texto, painel.template["regras"])
            except ErroDeFicha as erro:
                painel.valores.pop(campo["id"], None)  # inválido: o campo continua pendente
                problemas.append(f"**{campo['rotulo']}**: {erro}")
        painel.alerta = "\n".join(problemas) or None
        painel._montar()
        await interaction.response.edit_message(embed=painel.embed(), view=painel)

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        log.exception("Erro no formulário de criação", exc_info=error)
        if not interaction.response.is_done():
            await interaction.response.send_message("Algo deu errado. Tente de novo.", ephemeral=True)


# ----------------------------------------------------------------------
# Menus da tabela de habilidades
# ----------------------------------------------------------------------
class SelectHabilidade(discord.ui.Select):
    def __init__(self, painel: "CriacaoView"):
        opcoes = []
        for h in painel.hab_cfg["lista"]:
            valor = painel.habilidades.get(h["id"])
            opcoes.append(discord.SelectOption(
                label=f"{h['nome']}: {valor if valor else 'sem valor'}",
                value=h["id"],
                description=h["descricao"][:100],
                emoji=h.get("emoji"),
                default=h["id"] == painel.selecionada,
            ))
        super().__init__(placeholder="1) Escolha a habilidade", options=opcoes, row=0)
        self.painel = painel

    async def callback(self, interaction: discord.Interaction):
        self.painel.selecionada = self.values[0]
        self.painel.alerta = None
        self.painel._montar()
        await interaction.response.edit_message(embed=self.painel.embed(), view=self.painel)


class SelectValor(discord.ui.Select):
    def __init__(self, painel: "CriacaoView"):
        atual = painel.habilidades.get(painel.selecionada)
        opcoes = [
            discord.SelectOption(label=str(n), value=str(n), default=n == atual)
            for n in range(painel.hab_cfg["minimo"], painel.hab_cfg["maximo"] + 1)
        ]
        super().__init__(placeholder=f"2) Pontos de {painel.nome_selecionada()}", options=opcoes, row=1)
        self.painel = painel

    async def callback(self, interaction: discord.Interaction):
        painel = self.painel
        painel.habilidades[painel.selecionada] = int(self.values[0])
        painel.alerta = None
        painel.avancar_selecao()
        painel._montar()
        await interaction.response.edit_message(embed=painel.embed(), view=painel)


# ----------------------------------------------------------------------
# O passo a passo
# ----------------------------------------------------------------------
class CriacaoView(discord.ui.View):
    def __init__(self, bot, usuario):
        super().__init__(timeout=1800)
        self.bot = bot
        self.usuario = usuario
        self.template = bot.catalogo.template  # copia da hora em que o jogador começou
        self.hab_cfg = self.template["etapas"]["habilidades"]
        self.ids = [h["id"] for h in self.hab_cfg["lista"]]
        self.pagina = "dados"          # "dados", "visual" ou "habilidades"
        self.valores = {}              # campo -> valor já validado
        self.brutos = {}               # campo -> texto digitado (para preencher o formulário de novo)
        self.humano = False            # confirmou que o personagem é humano
        self.habilidades = {i: None for i in self.ids}
        self.selecionada = self.ids[0]
        self.alerta = None
        self.enviando = False
        self._montar()

    # ---- estado ----
    def nome_selecionada(self) -> str:
        return next(h["nome"] for h in self.hab_cfg["lista"] if h["id"] == self.selecionada)

    def avancar_selecao(self):
        """Depois de dar pontos, vai para a próxima habilidade ainda sem valor."""
        posicao = self.ids.index(self.selecionada)
        for h in self.ids[posicao + 1:] + self.ids[:posicao + 1]:
            if not self.habilidades[h]:
                self.selecionada = h
                return

    def etapa_completa(self, etapa: str) -> bool:
        return all(
            self.valores.get(c["id"]) not in (None, "")
            for c in self.template["etapas"][etapa]["campos"]
            if c.get("obrigatorio", True)
        )

    def dados_completos(self) -> bool:
        return self.etapa_completa("dados") and self.humano

    def situacao(self):
        return situacao_pontos(self.habilidades, self.hab_cfg["pontos_totais"], self.ids)

    def pode_enviar(self) -> bool:
        return self.dados_completos() and self.etapa_completa("visual") and self.situacao().pode_enviar

    # ---- visual ----
    def _linhas(self, etapa: str) -> list:
        linhas = []
        for c in self.template["etapas"][etapa]["campos"]:
            valor = self.valores.get(c["id"])
            if valor not in (None, ""):
                resumo = str(valor).replace("\n", " ")
                resumo = resumo if len(resumo) <= 60 else resumo[:57] + "…"
                linhas.append(f"✅ **{c['rotulo']}:** {resumo}")
            elif c.get("obrigatorio", True):
                linhas.append(f"⬜ **{c['rotulo']}:** *pendente*")
            else:
                linhas.append(f"➖ **{c['rotulo']}:** *nulo (opcional)*")
        return linhas

    def embed(self) -> discord.Embed:
        f = self.bot.embeds
        etapas = self.template["etapas"]
        if self.pagina == "dados":
            linhas = self._linhas("dados")
            linhas.append(f"{'✅' if self.humano else '⬜'} **Meu personagem é humano**")
            return f.criacao_etapa(1, etapas["dados"]["titulo"], etapas["dados"]["texto"], linhas,
                                   self.alerta, pronto=self.dados_completos())
        if self.pagina == "visual":
            return f.criacao_etapa(2, etapas["visual"]["titulo"], etapas["visual"]["texto"],
                                   self._linhas("visual"), self.alerta, pronto=self.etapa_completa("visual"))
        return f.criacao_habilidades(self.hab_cfg, self.habilidades, self.situacao(), self.alerta)

    # ---- botões ----
    def _botao(self, rotulo, callback, estilo=discord.ButtonStyle.secondary, desabilitado=False, linha=None, emoji=None):
        botao = discord.ui.Button(label=rotulo, style=estilo, disabled=desabilitado, row=linha, emoji=emoji)
        botao.callback = callback
        self.add_item(botao)

    def _montar(self):
        self.clear_items()
        primario, perigo, sucesso = (discord.ButtonStyle.primary, discord.ButtonStyle.danger, discord.ButtonStyle.success)
        if self.pagina == "dados":
            self._botao("Preencher dados", self._abrir("dados", 1), primario, linha=0)
            if campos_do_grupo(self.template, "dados", 2):
                self._botao("Mais campos (opcionais)", self._abrir("dados", 2), linha=0)
            self._botao("Meu personagem é humano", self._alternar_humano,
                        sucesso if self.humano else discord.ButtonStyle.secondary,
                        linha=0, emoji="✅" if self.humano else "⬜")
            self._botao("Continuar ▶", self._ir("visual"), primario, not self.dados_completos(), linha=1)
            self._botao("Cancelar", self._cancelar, perigo, linha=1)
        elif self.pagina == "visual":
            self._botao("Preencher visual", self._abrir("visual", 1), primario, linha=0)
            if campos_do_grupo(self.template, "visual", 2):
                self._botao("Mais campos (opcionais)", self._abrir("visual", 2), linha=0)
            self._botao("◀ Voltar", self._ir("dados"), linha=1)
            self._botao("Continuar ▶", self._ir("habilidades"), primario, not self.etapa_completa("visual"), linha=1)
            self._botao("Cancelar", self._cancelar, perigo, linha=1)
        else:
            self.add_item(SelectHabilidade(self))
            self.add_item(SelectValor(self))
            self._botao("◀ Voltar", self._ir("visual"), linha=2)
            self._botao("Zerar pontos", self._zerar, linha=2)
            self._botao("Enviar ao mestre ✅", self._enviar, sucesso, not self.pode_enviar(), linha=2)
            self._botao("Cancelar", self._cancelar, perigo, linha=2)

    # ---- ações ----
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.usuario.id:
            await interaction.response.send_message("Esta criação não é sua.", ephemeral=True)
            return False
        return True

    async def _atualizar(self, interaction: discord.Interaction):
        self._montar()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    def _abrir(self, etapa: str, grupo: int):
        async def callback(interaction: discord.Interaction):
            await interaction.response.send_modal(CamposModal(self, etapa, grupo))
        return callback

    def _ir(self, pagina: str):
        async def callback(interaction: discord.Interaction):
            self.pagina, self.alerta = pagina, None
            await self._atualizar(interaction)
        return callback

    async def _alternar_humano(self, interaction: discord.Interaction):
        self.humano = not self.humano
        self.alerta = None
        await self._atualizar(interaction)

    async def _zerar(self, interaction: discord.Interaction):
        self.habilidades = {i: None for i in self.ids}
        self.selecionada = self.ids[0]
        self.alerta = None
        await self._atualizar(interaction)

    async def _cancelar(self, interaction: discord.Interaction):
        self.stop()
        await interaction.response.edit_message(
            embed=self.bot.embeds.info("Criação cancelada", "Nada foi enviado. Clique no painel de novo quando quiser."),
            view=None,
        )

    async def _enviar(self, interaction: discord.Interaction):
        if self.enviando or not self.pode_enviar():
            self.alerta = "Preencha tudo e use exatamente os pontos de habilidade antes de enviar."
            await self._atualizar(interaction)
            return
        self.enviando = True
        # Criar cargo, mudar apelido e postar a ficha pode passar de 3 segundos:
        # primeiro respondemos ao Discord, depois editamos a mensagem com o resultado.
        await interaction.response.edit_message(
            embed=self.bot.embeds.info("Enviando a sua ficha...", "Aguarde alguns segundos."), view=None
        )
        try:
            resultado = await self.bot.criacao.concluir(
                interaction.guild, interaction.user, self.valores, self.habilidades
            )
        except ErroDeEnvio as erro:
            self.enviando = False
            self.pagina, self.alerta = erro.pagina, str(erro)
            self._montar()
            await interaction.edit_original_response(embed=self.embed(), view=self)
            return
        except Exception:
            log.exception("Erro inesperado ao concluir a ficha de %s", interaction.user)
            self.enviando = False
            self.alerta = "Algo deu errado ao enviar. Tente de novo; se repetir, avise o mestre."
            self._montar()
            await interaction.edit_original_response(embed=self.embed(), view=self)
            return

        self.stop()
        await interaction.edit_original_response(
            embed=self.bot.embeds.sucesso_criacao(
                resultado.nome, resultado.cargo, resultado.apelido_alterado, resultado.avisos
            ),
            view=None,
        )
