"""
embeds.py - Todos os embeds do bot saem daqui (item 2).

A FabricaEmbeds usa os temas de data/temas.json. Cada conversa (e cada nó)
pode escolher um tema, e a cor, o ícone e o nome do ambiente mudam sozinhos:

    criogenia  azul estéril, laboratório criogênico
    alerta     vermelho, radiação, fungos e perigo
    seguro     verde, áreas seguras
    info / sucesso / erro   mensagens do próprio bot

Formatação: narração em itálico, fala do NPC em citação (>), e no rodapé o
ambiente atual. O TTS lê apenas o texto da citação.
"""

from __future__ import annotations

import discord

from billybot.core.carregador import CATEGORIAS_DE_ITENS, hex_para_int
from billybot.core.ficha_regras import HABILIDADES, somar
from billybot.core.motor import aplicar_variaveis

TEMA_PADRAO = {"cor": "#8A9199", "icone": "", "nome": ""}


def nome_do(jogador) -> str:
    """Nome usado no lugar de {jogador}. Sem jogador marcado, vira 'viajante'."""
    return jogador.display_name if jogador else "viajante"


def barra(atual: int, maximo: int, tamanho: int = 10) -> str:
    """Barra de saúde em texto: ▰▰▰▰▰▱▱▱▱▱"""
    if not maximo:
        return "▱" * tamanho  # sem saúde máxima definida, mostra a barra vazia
    cheios = round(tamanho * atual / maximo)
    if atual > 0 and cheios == 0:
        cheios = 1  # com vida sobrando, nunca mostra a barra totalmente vazia
    cheios = max(0, min(tamanho, cheios))
    return "▰" * cheios + "▱" * (tamanho - cheios)


def _citar(texto: str) -> str:
    """Põe cada linha da fala em citação do Discord ('> ')."""
    return "\n".join(f"> {linha}" for linha in texto.splitlines() or [texto])


class FabricaEmbeds:
    def __init__(self, temas: dict, itens: dict | None = None, template: dict | None = None,
                 estados: dict | None = None):
        self.temas = temas  # o !recarregar troca estes dicionários (veja atualizar)
        self.itens = itens or {}
        self.template = template or {}   # criação de personagem (2.1.1)
        self.estados = estados or {}     # definições de humor e emoções

    def atualizar(self, catalogo) -> None:
        """Usado pelo !recarregar: troca temas, itens, template e estados de uma vez."""
        self.temas, self.itens = catalogo.temas, catalogo.itens
        self.template, self.estados = catalogo.template, catalogo.estados

    def tema(self, chave: str | None) -> dict:
        return self.temas.get(chave or "padrao") or self.temas.get("padrao") or TEMA_PADRAO

    def resolver_visual(self, conversa: dict, no: dict) -> tuple[int, str]:
        """Cor e etiqueta do ambiente de um nó.

        Precedência da cor: 'cor' do nó > tema do nó > 'cor' da conversa > tema da conversa.
        """
        tema_do_no = no.get("tema")
        tema = self.tema(tema_do_no or conversa.get("tema"))
        cor = no.get("cor") or (None if tema_do_no else conversa.get("cor")) or tema["cor"]
        etiqueta = f"{tema.get('icone', '')} {tema.get('nome', '')}".strip()
        return hex_para_int(cor), etiqueta

    # ------------------------------------------------------------------
    # Conversas
    # ------------------------------------------------------------------
    def no_de_conversa(
        self, conversa, no, jogador, reacao=None, encerrada=False, avatar_url=None
    ) -> discord.Embed:
        nome = nome_do(jogador)

        def v(texto):
            return aplicar_variaveis(texto, conversa, nome)

        partes = []
        # Narração (itálico): a reação à resposta anterior + a cena do nó.
        narracao = " ".join(t for t in (reacao, no.get("narracao")) if t)
        if narracao:
            partes.append(f"*{v(narracao)}*")
        # Fala do NPC (citação): é só isto que o TTS lê.
        if no.get("fala"):
            partes.append(_citar(v(no["fala"])))
        if no.get("narracao_final"):
            partes.append(f"*{v(no['narracao_final'])}*")

        cor, etiqueta = self.resolver_visual(conversa, no)
        embed = discord.Embed(
            title=None if avatar_url else conversa["npc"],
            description="\n\n".join(partes) or "...",
            color=cor,
        )
        if avatar_url:
            # Foto de perfil redonda ao lado do nome, como num chat
            embed.set_author(name=conversa["npc"], icon_url=avatar_url)
        if conversa.get("imagem"):
            embed.set_thumbnail(url=conversa["imagem"])
        if no.get("itens"):
            embed.add_field(
                name="Itens obtidos",
                value="\n".join(f"• {v(item)}" for item in no["itens"]),
                inline=False,
            )

        rodape = [etiqueta] if etiqueta else []
        rodape.append(f"Conversa com {jogador.display_name}" if jogador else "Conversa aberta a todos")
        if encerrada:
            rodape.append("Conversa encerrada")
        embed.set_footer(text=" • ".join(rodape))
        return embed

    # ------------------------------------------------------------------
    # Mensagens do próprio bot
    # ------------------------------------------------------------------
    def _simples(self, chave_tema: str, titulo: str, texto: str | None) -> discord.Embed:
        tema = self.tema(chave_tema)
        icone = tema.get("icone", "")
        return discord.Embed(
            title=f"{icone} {titulo}".strip(),
            description=texto,
            color=hex_para_int(tema["cor"]),
        )

    def info(self, titulo: str, texto: str | None = None) -> discord.Embed:
        return self._simples("info", titulo, texto)

    def sucesso(self, titulo: str, texto: str | None = None) -> discord.Embed:
        return self._simples("sucesso", titulo, texto)

    def erro(self, titulo: str, texto: str | None = None) -> discord.Embed:
        return self._simples("erro", titulo, texto)

    def lista_de_conversas(self, conversas: dict) -> discord.Embed:
        grupos = {"npc": [], "historia": []}
        for chave, conversa in conversas.items():
            linha = f"`!{chave} [@jogador]` — {conversa['descricao']}"
            grupos.setdefault(conversa.get("tipo", "npc"), []).append(linha)

        partes = []
        if grupos["npc"]:
            partes.append("**NPCs**\n" + "\n".join(grupos["npc"]))
        if grupos["historia"]:
            partes.append("**História**\n" + "\n".join(grupos["historia"]))
        texto = "\n\n".join(partes) or "Nenhuma conversa encontrada na pasta `data/`."
        if len(texto) > 4000:  # limite do Discord é 4096
            texto = texto[:3990] + "\n…"
        return self.info("Conversas disponíveis", texto)

    # ------------------------------------------------------------------
    # Ficha, inventário e memória (itens 3 e 4)
    # ------------------------------------------------------------------
    def texto_do_inventario(self, inventario: dict) -> str:
        if not inventario:
            return "*Vazio*"
        grupos: dict = {}
        for item_id, quantidade in sorted(inventario.items()):
            item = self.itens.get(item_id, {"nome": item_id, "categoria": "diverso"})
            emoji = item.get("emoji") or CATEGORIAS_DE_ITENS.get(item.get("categoria", "diverso"), ("▫️",))[0]
            grupos.setdefault(item.get("categoria", "diverso"), []).append(
                f"{emoji} {item['nome']} ×{quantidade}"
            )
        blocos = [
            f"**{titulo}**\n" + "\n".join(grupos[categoria])
            for categoria, (_, titulo) in CATEGORIAS_DE_ITENS.items()
            if categoria in grupos
        ]
        texto = "\n\n".join(blocos)
        return texto if len(texto) <= 1000 else texto[:990] + "\n…"

    def ficha(self, personagem: dict, inventario: dict, usuario=None, marcas: list | None = None,
              habilidades: dict | None = None, estados: dict | None = None, titulo: str | None = None):
        """Ficha do personagem. A cor segue a saúde: verde, âmbar ou vermelho."""
        atual, maximo = personagem["saude"], personagem["saude_max"]
        razao = atual / maximo if maximo else 0
        tema = self.tema("seguro" if razao >= 0.6 else "aviso" if razao >= 0.3 else "alerta")

        embed = discord.Embed(
            title=(titulo or f"{tema.get('icone', '')} Ficha de {personagem['personagem']}").strip(),
            color=hex_para_int(tema["cor"]),
        )
        embed.add_field(name="Saúde", value=f"{barra(atual, maximo)}  {atual}/{maximo}", inline=False)
        embed.add_field(name="Status", value=personagem["status"], inline=True)
        embed.add_field(name="Local", value=personagem["local"], inline=True)
        if habilidades:
            embed.add_field(name="Habilidades", value=self.tabela_de_habilidades(habilidades), inline=False)
        embed.add_field(name="Inventário", value=self.texto_do_inventario(inventario), inline=False)
        if estados:
            embed.add_field(name="Humor e emoções", value=self.texto_dos_estados(estados), inline=False)
        if marcas is not None:  # só o mestre vê as marcas
            texto = "\n".join(f"• `{m['marca']}`" for m in marcas) or "*Nenhuma*"
            embed.add_field(name="Escolhas marcantes", value=texto[:1000], inline=False)

        avatar = getattr(getattr(usuario, "display_avatar", None), "url", None)
        if avatar:
            embed.set_thumbnail(url=avatar)
        embed.set_footer(text="Subsolo 57 • Ficha de sobrevivente")
        return embed

    def memoria(self, jogador, resumo: list, marcas: list) -> discord.Embed:
        linhas = [
            f"`{r['conversa']}`: {r['execucoes']} vez(es), {r['cartas']} carta(s) vista(s), "
            f"último final: {r['ultimo_final'] or 'sem final'}"
            for r in resumo
        ]
        embed = self.info(f"Memória de {jogador.display_name}")
        embed.add_field(name="Conversas", value="\n".join(linhas)[:1000] or "*Nenhuma conversa registrada*", inline=False)
        embed.add_field(
            name="Marcas",
            value="\n".join(f"• `{m['marca']}` ({m['conversa']}, {m['quando'][:10]})" for m in marcas)[:1000]
            or "*Nenhuma*",
            inline=False,
        )
        return embed

    def lista_de_itens(self) -> discord.Embed:
        grupos: dict = {}
        for item_id, item in self.itens.items():
            emoji = item.get("emoji") or CATEGORIAS_DE_ITENS[item.get("categoria", "diverso")][0]
            grupos.setdefault(item.get("categoria", "diverso"), []).append(f"`{item_id}` — {emoji} {item['nome']}")
        blocos = [
            f"**{titulo}**\n" + "\n".join(grupos[categoria])
            for categoria, (_, titulo) in CATEGORIAS_DE_ITENS.items()
            if categoria in grupos
        ]
        texto = "\n\n".join(blocos) or "Nenhum item cadastrado em `data/itens.json`."
        if len(texto) > 4000:
            texto = texto[:3990] + "\n…"
        return self.info("Itens cadastrados", texto)

    # ------------------------------------------------------------------
    # Criação de personagem, humor e fichas completas (versão 2.1.1)
    # ------------------------------------------------------------------
    def _lista_de_habilidades(self) -> list:
        lista = self.template.get("etapas", {}).get("habilidades", {}).get("lista")
        return lista or [{"id": h, "nome": h.capitalize()} for h in HABILIDADES]

    def _maximo_de_habilidade(self) -> int:
        return self.template.get("etapas", {}).get("habilidades", {}).get("maximo", 10)

    def tabela_de_habilidades(self, habilidades: dict) -> str:
        """A 'tabela' das habilidades: uma linha por habilidade, com barra e valor."""
        maximo = self._maximo_de_habilidade()
        linhas = []
        for h in self._lista_de_habilidades():
            valor = habilidades.get(h["id"])
            barra_texto = barra(valor or 0, maximo)
            linhas.append(f"{h.get('emoji', '▫️')} **{h['nome']}** `{barra_texto}` **{valor if valor else '—'}**")
        return "\n".join(linhas)

    def texto_dos_estados(self, estados: dict) -> str:
        """Humor e emoções (medo, confiança...), com barra. Variáveis fora do JSON aparecem com o id."""
        linhas = []
        for variavel, valor in estados.items():
            d = self.estados.get(variavel, {"nome": variavel, "minimo": 0, "maximo": 100})
            largura = d["maximo"] - d["minimo"]
            linhas.append(
                f"{d.get('emoji', '▫️')} **{d['nome']}** `{barra(valor - d['minimo'], largura)}` {valor}/{d['maximo']}"
            )
        return "\n".join(linhas)[:1000] or "*Sem variáveis*"

    def painel_criacao(self) -> discord.Embed:
        """A caixa de texto do canal de criação (o botão 'Crie seu personagem' fica abaixo dela)."""
        painel = self.template["painel"]
        return discord.Embed(
            title=f"🧬 {painel['titulo']}",
            description=painel["texto"],
            color=hex_para_int(self.tema("criogenia")["cor"]),
        )

    def criacao_etapa(self, passo: int, titulo: str, texto: str, linhas: list,
                      alerta: str | None = None, pronto: bool = False) -> discord.Embed:
        tema = self.tema("sucesso" if pronto else "criogenia")
        embed = discord.Embed(
            title=f"Passo {passo} de 3 — {titulo}",
            description=texto + "\n\n" + "\n".join(linhas),
            color=hex_para_int(tema["cor"]),
        )
        if alerta:
            embed.add_field(name="⚠️ Atenção", value=alerta[:1000], inline=False)
        embed.set_footer(text="Só você vê esta mensagem. Se ficar parado por muito tempo, clique de novo no painel.")
        return embed

    def criacao_habilidades(self, cfg: dict, habilidades: dict, situacao, alerta: str | None = None) -> discord.Embed:
        total = cfg["pontos_totais"]
        nomes = {h["id"]: h["nome"] for h in cfg["lista"]}
        if situacao.estado == "ok":
            aviso, tema = f"✅ **{situacao.soma}/{total}** — tudo certo! Já pode enviar ao mestre.", "sucesso"
        elif situacao.estado == "passou":
            aviso = f"⛔ **{situacao.soma}/{total}** — passou **{situacao.diferenca}** ponto(s). Reduza alguma habilidade."
            tema = "erro"
        elif situacao.estado == "faltam":
            aviso = f"⚠️ **{situacao.soma}/{total}** — faltam **{situacao.diferenca}** ponto(s) para chegar a {total}."
            tema = "aviso"
        else:
            aviso = f"⚠️ **{situacao.soma}/{total}** — falta preencher: {', '.join(nomes[i] for i in situacao.faltando)}."
            tema = "aviso"
        if situacao.estado in ("faltam", "passou") and situacao.faltando:
            aviso += f"\nSem valor ainda: {', '.join(nomes[i] for i in situacao.faltando)}."

        embed = discord.Embed(
            title=f"Passo 3 de 3 — {cfg['titulo']}",
            description=f"{cfg['texto']}\n\n{self.tabela_de_habilidades(habilidades)}\n\n{aviso}",
            color=hex_para_int(self.tema(tema)["cor"]),
        )
        if alerta:
            embed.add_field(name="⚠️ Atenção", value=alerta[:1000], inline=False)
        embed.set_footer(text="Só você vê esta mensagem.")
        return embed

    def sucesso_criacao(self, nome: str, cargo=None, apelido_alterado: bool = False, avisos: list | None = None):
        linhas = [f"Seu personagem **{nome}** foi criado e a ficha já está com o mestre.", ""]
        linhas.append(f"• Cargo: {cargo.mention}" if cargo is not None else "• Cargo: não consegui criar (o mestre foi avisado)")
        linhas.append(f"• Apelido no servidor: **{nome}**" if apelido_alterado else "• Apelido: não consegui mudar (o mestre foi avisado)")
        linhas += ["", "Use `/sheet` para ver a sua ficha a qualquer momento."]
        embed = self.sucesso("Ficha enviada ao mestre!", "\n".join(linhas))
        if avisos:
            embed.add_field(name="⚠️ Avisos", value="\n".join(f"• {a}" for a in avisos)[:1000], inline=False)
        return embed

    @staticmethod
    def _nulo(valor) -> str:
        return str(valor)[:1000] if valor else "*Nulo*"

    def ficha_para_o_mestre(self, jogador_id: int, ficha: dict, personagem: dict, inventario: dict,
                            estados: dict, marcas: list, cargo_id=None) -> list:
        """A ficha completa do mestre: 4 embeds (dados, visual, habilidades e humor, estado de jogo).

        O serviço de criação envia os dois primeiros e os dois últimos em mensagens separadas,
        porque o Discord aceita no máximo 6000 caracteres por mensagem.
        """
        cor = hex_para_int(self.tema("criogenia")["cor"])
        dados = discord.Embed(title=f"📋 Ficha de {ficha['nome']}", description=ficha["historia"], color=cor)
        dados.add_field(name="Jogador", value=f"<@{jogador_id}>", inline=True)
        dados.add_field(name="Idade", value=str(ficha["idade"]), inline=True)
        dados.add_field(name="Trabalho", value=ficha["trabalho"], inline=True)
        dados.add_field(name="Experiências", value=ficha["experiencias"], inline=False)
        dados.add_field(name="Vícios", value=self._nulo(ficha["vicios"]), inline=False)
        dados.add_field(name="Cargo", value=f"<@&{cargo_id}>" if cargo_id else "*Não criado*", inline=True)
        dados.add_field(name="Apelido", value=ficha["nome"], inline=True)

        visual = discord.Embed(title="🎭 Visual do personagem", color=cor)
        for rotulo, chave in (
            ("Cabelo", "cabelo"), ("Características faciais", "caracteristicas_faciais"),
            ("Características corporais", "caracteristicas_corporais"), ("Vestimenta", "vestimenta"),
            ("Acessórios", "acessorios"), ("Tatuagens", "tatuagens"), ("Referências", "referencias"),
        ):
            visual.add_field(name=rotulo, value=self._nulo(ficha[chave]), inline=False)

        habilidades = self.ficha_habilidades(ficha)
        total = somar(habilidades)
        pontos = discord.Embed(
            title="🧪 Habilidades e humor",
            description=f"{self.tabela_de_habilidades(habilidades)}\n\n**Total:** {total} pontos",
            color=cor,
        )
        if estados:
            pontos.add_field(name="Humor e emoções (a versão 2.2.0 vai usar)", value=self.texto_dos_estados(estados), inline=False)

        jogo = self.ficha(personagem, inventario, marcas=marcas, titulo="🎮 Estado de jogo")
        return [dados, visual, pontos, jogo]

    @staticmethod
    def ficha_habilidades(ficha: dict) -> dict:
        return {h: ficha[h] for h in HABILIDADES}

    def historico(self, resumo: list) -> discord.Embed:
        linhas = [f"• `{r['conversa']}`: {r['execucoes']} vez(es), {r['cartas']} carta(s) vista(s)" for r in resumo]
        return self.info("Histórico de conversas", "\n".join(linhas)[:4000] or "Você ainda não fez nenhuma conversa.")

    def paginas_da_ficha(self, personagem: dict, inventario: dict, ficha: dict | None, estados: dict,
                         resumo: list, usuario=None, marcas: list | None = None) -> dict:
        """As páginas do /sheet: Resumo, História, Visual e Histórico (o mestre também vê as marcas)."""
        habilidades = self.ficha_habilidades(ficha) if ficha else None
        paginas = {"Resumo": self.ficha(personagem, inventario, usuario, marcas, habilidades, estados)}

        if ficha:
            historia = discord.Embed(title=f"📖 História de {ficha['nome']}", description=ficha["historia"],
                                     color=hex_para_int(self.tema("criogenia")["cor"]))
            historia.add_field(name="Idade", value=str(ficha["idade"]), inline=True)
            historia.add_field(name="Trabalho", value=ficha["trabalho"], inline=True)
            historia.add_field(name="Experiências", value=ficha["experiencias"], inline=False)
            historia.add_field(name="Vícios", value=self._nulo(ficha["vicios"]), inline=False)
            visual = discord.Embed(title=f"🎭 Visual de {ficha['nome']}", color=hex_para_int(self.tema("criogenia")["cor"]))
            for rotulo, chave in (
                ("Cabelo", "cabelo"), ("Características faciais", "caracteristicas_faciais"),
                ("Características corporais", "caracteristicas_corporais"), ("Vestimenta", "vestimenta"),
                ("Acessórios", "acessorios"), ("Tatuagens", "tatuagens"), ("Referências", "referencias"),
            ):
                visual.add_field(name=rotulo, value=self._nulo(ficha[chave]), inline=False)
            paginas["História"], paginas["Visual"] = historia, visual
        else:
            sem = self.info("Sem ficha de criação", "Este personagem foi criado direto pelo mestre, sem o formulário.")
            paginas["História"], paginas["Visual"] = sem, sem
        paginas["Histórico"] = self.historico(resumo)
        return paginas
