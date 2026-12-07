"""
criacao.py - Criação de personagem e cargos do servidor (versão 2.1.1).

Para o mestre (no canal de comandos):
    !liberar_criacao             publica o painel "Crie seu personagem" no canal de criação
    !fechar_criacao              remove o painel
    !refazer @jogador confirmar  apaga a ficha, o cargo e o apelido para o jogador criar de novo

Automático:
    quem entra no servidor do RPG recebe o cargo ESPECTADOR;
    o ESPECTADOR sai quando o jogador cria a ficha ou quando o mestre dá outro cargo.
"""

import logging

import discord
from discord.ext import commands

from billybot.services import servidor
from billybot.ui.criacao import PainelCriacaoView

log = logging.getLogger("billybot.criacao")

CONFIG_PAINEL = "painel_criacao"  # "canal_id:mensagem_id" do painel publicado


class Criacao(commands.Cog):
    """Criação de personagem."""

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        # View persistente: o botão do painel continua funcionando depois de reiniciar o bot
        self.bot.add_view(PainelCriacaoView(self.bot))

    # ------------------------------------------------------------------
    # Painel (só o mestre libera)
    # ------------------------------------------------------------------
    async def _apagar_painel(self) -> bool:
        guardado = await self.bot.banco.config_obter(CONFIG_PAINEL)
        if not guardado:
            return False
        canal_id, mensagem_id = (int(x) for x in guardado.split(":"))
        canal = self.bot.get_channel(canal_id)
        if canal is not None:
            try:
                mensagem = await canal.fetch_message(mensagem_id)
                await mensagem.delete()
            except discord.HTTPException:
                pass  # já foi apagada à mão
        await self.bot.banco.config_apagar(CONFIG_PAINEL)
        return True

    @commands.command(name="liberar_criacao", help="Publica o painel 'Crie seu personagem' no canal de criação.")
    async def liberar_criacao(self, ctx):
        bot, s = self.bot, self.bot.settings
        canal = bot.get_channel(s.canal_criacao_id) if s.canal_criacao_id else None
        if canal is None:
            await ctx.send(embed=bot.embeds.erro(
                "Canal de criação não encontrado",
                "Defina o `CANAL_CRIACAO_ID` no `.env` (e confirme que o bot enxerga o canal).",
            ))
            return
        if not s.canal_fichas_id or bot.get_channel(s.canal_fichas_id) is None:
            await ctx.send(embed=bot.embeds.erro(
                "Canal de fichas não encontrado",
                "Defina o `CANAL_FICHAS_ID` no `.env` antes de liberar: é para lá que as fichas vão.",
            ))
            return

        await self._apagar_painel()  # só existe um painel por vez
        try:
            mensagem = await canal.send(embed=bot.embeds.painel_criacao(), view=PainelCriacaoView(bot))
        except discord.Forbidden:
            await ctx.send(embed=bot.embeds.erro("Sem permissão", f"O bot não pode escrever em {canal.mention}."))
            return
        await bot.banco.config_definir(CONFIG_PAINEL, f"{canal.id}:{mensagem.id}")
        await ctx.send(embed=bot.embeds.sucesso(
            "Criação liberada", f"O painel está em {canal.mention}. As fichas chegarão em <#{s.canal_fichas_id}>."
        ))

    @commands.command(name="fechar_criacao", help="Remove o painel 'Crie seu personagem'.")
    async def fechar_criacao(self, ctx):
        if await self._apagar_painel():
            await ctx.send(embed=self.bot.embeds.sucesso("Criação fechada", "O painel foi removido."))
        else:
            await ctx.send(embed=self.bot.embeds.info("Nada para fechar", "Não há painel de criação publicado."))

    @commands.command(name="refazer", help="Apaga a ficha para o jogador criar de novo. Uso: !refazer @jogador confirmar")
    async def refazer(self, ctx, jogador: discord.Member, confirmar: str = None):
        bot = self.bot
        ficha = await bot.fichas.obter(jogador.id)
        if ficha is None:
            await ctx.send(embed=bot.embeds.erro("Sem ficha", f"{jogador.display_name} ainda não criou uma ficha."))
            return
        if confirmar != "confirmar":
            await ctx.send(embed=bot.embeds.info(
                "Confirme para refazer",
                f"Isto apaga a ficha **{ficha['nome']}**, o cargo e o apelido de {jogador.display_name}, "
                "que volta a ser ESPECTADOR. O inventário e a memória de escolhas continuam. "
                "Repita o comando terminando com `confirmar`.",
            ))
            return
        avisos = await servidor.desfazer_ficha(jogador.guild, jogador, ficha["cargo_id"], bot.settings.cargo_espectador)
        await bot.fichas.apagar(jogador.id)
        embed = bot.embeds.sucesso(
            "Ficha apagada", f"{jogador.display_name} já pode usar o painel de novo."
        )
        if avisos:
            embed.add_field(name="⚠️ Avisos", value="\n".join(f"• {a}" for a in avisos), inline=False)
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # Cargo de espectador
    # ------------------------------------------------------------------
    def _servidor_do_rpg(self, guild) -> bool:
        guild_id = self.bot.settings.guild_id
        return guild_id == 0 or guild.id == guild_id

    @commands.Cog.listener()
    async def on_member_join(self, membro):
        if membro.bot or not self._servidor_do_rpg(membro.guild):
            return
        await servidor.dar_espectador(membro, self.bot.settings.cargo_espectador)

    @commands.Cog.listener()
    async def on_member_update(self, antes, depois):
        """O ESPECTADOR sai quando o mestre dá qualquer outro cargo (ou o bot cria o cargo do personagem)."""
        if depois.bot or not self._servidor_do_rpg(depois.guild):
            return
        nome = self.bot.settings.cargo_espectador
        tinha = {cargo.id for cargo in antes.roles}
        ganhos = [c for c in depois.roles if c.id not in tinha and c.name != nome and not c.managed]
        if not ganhos:
            return
        espectador = discord.utils.get(depois.roles, name=nome)
        if espectador is not None:
            try:
                await depois.remove_roles(espectador, reason="O jogador recebeu outro cargo")
            except discord.HTTPException as erro:
                log.warning("Não consegui tirar o cargo %s de %s: %s", nome, depois, erro)


async def setup(bot):
    await bot.add_cog(Criacao(bot))
