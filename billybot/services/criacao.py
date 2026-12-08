"""
criacao.py - Concluir a criação de personagem (versão 2.1.1).

Recebe os dados já preenchidos no passo a passo e faz, nesta ordem:
  1. confere as habilidades (soma exata) e grava a ficha no banco;
  2. cria o cargo NOME SOBRENOME com cor aleatória, tira o ESPECTADOR e muda o apelido;
  3. manda a ficha completa para o canal de fichas do mestre.

O banco é a fonte da verdade: se o Discord recusar um cargo ou apelido, a ficha continua salva
e o problema vira um aviso (para o jogador e para o mestre).
"""

import logging

import discord

from billybot.core.ficha_regras import ErroDeFicha, cor_aleatoria, preparar_habilidades
from billybot.services import servidor
from billybot.services.fichas import COLUNAS_DADOS, FichaExistente, NomeEmUso

log = logging.getLogger("billybot.criacao")


class ErroDeEnvio(ErroDeFicha):
    """Erro ao concluir a ficha. 'pagina' diz para qual passo o jogador deve voltar."""

    def __init__(self, mensagem: str, pagina: str = "dados"):
        super().__init__(mensagem)
        self.pagina = pagina


class ResultadoCriacao:
    def __init__(self, ficha, cargo, apelido_alterado, avisos, mensagem):
        self.ficha = ficha
        self.nome = ficha["nome"]
        self.cargo = cargo
        self.apelido_alterado = apelido_alterado
        self.avisos = avisos
        self.mensagem = mensagem


class ServicoCriacao:
    def __init__(self, bot):
        self.bot = bot

    async def concluir(self, guild, membro, valores: dict, habilidades: dict) -> ResultadoCriacao:
        bot = self.bot
        template = bot.catalogo.template
        cfg = template["etapas"]["habilidades"]
        nomes = {h["id"]: h["nome"] for h in cfg["lista"]}

        try:
            finais, removidos = preparar_habilidades(
                habilidades, cfg["pontos_totais"], cfg["minimo"], cfg["maximo"], nomes=nomes
            )
        except ErroDeFicha as erro:
            raise ErroDeEnvio(str(erro), "habilidades") from erro
        if removidos:
            log.info("Habilidades acima do total: o bot removeu pontos das mais altas: %s", removidos)

        dados = {coluna: valores.get(coluna) for coluna in COLUNAS_DADOS}
        iniciais = {variavel: d["inicial"] for variavel, d in bot.catalogo.estados.items()}
        try:
            ficha = await bot.fichas.salvar(membro.id, dados, finais, iniciais)
        except NomeEmUso as erro:
            raise ErroDeEnvio(f"Já existe um personagem chamado **{dados['nome']}**. Escolha outro nome.", "dados") from erro
        except FichaExistente as erro:
            raise ErroDeEnvio("Você já tem uma ficha. Peça ao mestre para refazer, se for preciso.", "dados") from erro

        cor = cor_aleatoria(template["regras"]["cores_proibidas"])
        resultado_servidor = await servidor.aplicar_ficha(
            guild, membro, ficha["nome"], cor, bot.settings.cargo_espectador
        )
        avisos = list(resultado_servidor.avisos)
        if resultado_servidor.cargo is not None:
            await bot.fichas.definir_cargo(membro.id, resultado_servidor.cargo.id)
            ficha["cargo_id"] = resultado_servidor.cargo.id

        mensagem = await self._publicar(membro, ficha, avisos)
        return ResultadoCriacao(
            ficha, resultado_servidor.cargo, resultado_servidor.apelido_alterado, avisos, mensagem
        )

    async def _publicar(self, membro, ficha: dict, avisos: list):
        """Manda a ficha completa para o canal do mestre (em 2 mensagens). Falhas viram avisos."""
        bot = self.bot
        canal = bot.get_channel(bot.settings.canal_fichas_id) if bot.settings.canal_fichas_id else None
        if canal is None:
            avisos.append("O canal de fichas do mestre não foi encontrado: avise o mestre.")
            log.warning("CANAL_FICHAS_ID não encontrado: a ficha de %s não foi publicada.", ficha["nome"])
            return None

        personagem = await bot.personagens.obter(membro.id)
        inventario = await bot.personagens.inventario(membro.id)
        estados = await bot.estados.obter(membro.id)
        marcas = await bot.memoria.marcas(membro.id)
        embeds = bot.embeds.ficha_para_o_mestre(
            membro.id, ficha, personagem, inventario, estados, marcas, ficha.get("cargo_id")
        )
        conteudo = None
        if avisos:
            conteudo = "⚠️ **Atenção, mestre:**\n" + "\n".join(f"• {a}" for a in avisos)
        # O Discord limita cada mensagem a 6000 caracteres somando todos os embeds. A ficha com tudo
        # no máximo passa disso, então vai em duas mensagens: (dados + visual) e (habilidades + jogo).
        try:
            mensagem = await canal.send(content=conteudo, embeds=embeds[:2])
            await canal.send(embeds=embeds[2:])
        except discord.HTTPException as erro:
            avisos.append(f"Não consegui enviar a ficha ao canal do mestre ({erro}). Avise o mestre.")
            return None
        await bot.fichas.definir_mensagem(membro.id, mensagem.id)  # guarda a primeira mensagem
        return mensagem
