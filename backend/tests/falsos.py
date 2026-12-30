"""O tradutor do computador, de mentira: nenhum teste baixa ou liga o modelo."""

import threading

from app.pipeline.importacao import ErroImportacao


class IAFalsa:
    """Responde com `respostas[texto]` (uma lista: a resposta de cada tentativa) ou "Fala número N.". `jeitos[texto]` são
    as outras maneiras de dizer que ela conhece, da mais provável para a menos, com quanto cada uma é menos provável que a
    primeira (sem número: 0)."""

    def __init__(self, respostas=None, falha_em=None, nao_liga=False, jeitos=None):
        self.respostas, self.falha_em, self.nao_liga, self.jeitos = respostas or {}, falha_em, nao_liga, jeitos or {}
        self.pedidos = []  # (texto, falas anteriores, tentativa)
        self.grupos = []  # (textos, falas anteriores)
        self.procuras = []  # (fala, textos do grupo, traduções das que vêm antes dela, perda)
        self.ligada = False
        self.trava = threading.Lock()

    def baixar(self, ao_avisar):
        ao_avisar("Baixando o tradutor gratuito…")

    def carregar(self):
        if self.nao_liga:
            raise ErroImportacao("Não consegui ligar o tradutor gratuito neste computador.")
        self.ligada = True

    def descarregar(self):
        self.ligada = False

    def traduzir(self, texto, antes=(), tentativa=0):
        assert self.ligada
        if texto == self.falha_em:
            raise ErroImportacao("O tradutor gratuito parou de responder.")
        self.pedidos.append((texto, list(antes), tentativa))
        opcoes = self.respostas.get(texto, [f"Fala número {len(self.pedidos)}."])
        return opcoes[min(tentativa, len(opcoes) - 1)]

    def traduzir_juntas(self, textos, antes=()):
        """Falas seguidas num pedido só. Sem resposta pronta para o grupo, "as linhas não bateram" (cada fala
        vai sozinha)."""
        assert self.ligada
        self.grupos.append((tuple(textos), list(antes)))
        return self.respostas.get(tuple(textos), [])

    def de_outro_jeito(self, textos, feitas, antes, onde_trocar, perda):
        assert self.ligada
        self.procuras.append((textos[len(feitas)], tuple(textos), tuple(feitas), perda))
        jeitos = [j if isinstance(j, tuple) else (j, 0.0) for j in self.jeitos.get(textos[len(feitas)], [])]
        return next((j for j, menos in jeitos if menos < perda and onde_trocar(j) is None), None)

    @property
    def recebidos(self):
        return [texto for texto, _antes, _tentativa in self.pedidos]
