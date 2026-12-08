"""As mensagens do main.py quando o Discord recusa o login ou as intents privilegiadas."""

import discord
import pytest

import main
from billybot.config import Settings


def _simular(monkeypatch, settings, erro):
    monkeypatch.setattr(Settings, "carregar", classmethod(lambda cls: settings))

    def run(self, *args, **kwargs):
        raise erro

    monkeypatch.setattr(main.BillyBot, "run", run)


def test_intents_privilegiadas_recusadas_explicam_o_que_ativar(monkeypatch, settings):
    _simular(monkeypatch, settings, discord.PrivilegedIntentsRequired(None))
    with pytest.raises(SystemExit) as saida:
        main.main()
    mensagem = str(saida.value)
    assert "SERVER MEMBERS INTENT" in mensagem and "MESSAGE CONTENT INTENT" in mensagem


def test_token_recusado_mostra_o_diagnostico(monkeypatch, settings, capsys):
    _simular(monkeypatch, settings, discord.LoginFailure("token ruim"))
    with pytest.raises(SystemExit) as saida:
        main.main()
    assert "Reset Token" in str(saida.value)
    assert "tamanho do token" in capsys.readouterr().out


def test_sem_token_nao_tenta_ligar(monkeypatch, settings):
    monkeypatch.setattr(Settings, "carregar", classmethod(lambda cls: dataclasses_replace(settings)))
    with pytest.raises(SystemExit, match="DISCORD_BOT_TOKEN"):
        main.main()


def dataclasses_replace(settings):
    import dataclasses
    return dataclasses.replace(settings, token=None)
