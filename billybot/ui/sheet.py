"""
sheet.py - As páginas do /sheet: Resumo, História, Visual e Histórico.
"""

import discord


class SheetView(discord.ui.View):
    def __init__(self, dono_id: int, paginas: dict, atual: str = "Resumo", timeout: int = 300):
        super().__init__(timeout=timeout)
        self.dono_id = dono_id
        self.paginas = paginas
        self.atual = atual
        self._montar()

    def _montar(self):
        self.clear_items()
        for nome in self.paginas:
            botao = discord.ui.Button(
                label=nome,
                style=discord.ButtonStyle.primary if nome == self.atual else discord.ButtonStyle.secondary,
                disabled=nome == self.atual,  # a página aberta não precisa de clique
            )
            botao.callback = self._ir(nome)
            self.add_item(botao)

    def _ir(self, nome: str):
        async def callback(interaction: discord.Interaction):
            self.atual = nome
            self._montar()
            await interaction.response.edit_message(embed=self.paginas[nome], view=self)
        return callback

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.dono_id:
            await interaction.response.send_message("Esta ficha não é sua.", ephemeral=True)
            return False
        return True
