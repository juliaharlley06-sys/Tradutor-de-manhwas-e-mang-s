"""Tradução dos textos para o português brasileiro com o Claude (API da Anthropic).

- Modelo: Claude Opus 5.5, com o recurso de "fallback" do servidor ligado (se o modelo recusar
  um trecho por engano, o próprio servidor tenta de novo num modelo alternativo).
- Resposta em JSON garantido por esquema (structured outputs).
- As instruções fixas e o glossário vão no "system" com cache, para baratear os pedidos seguintes.
- Os textos são mandados em partes (até TAMANHO_PARTE por pedido), na ordem de leitura.
"""

import json
from dataclasses import dataclass, field

import anthropic

from app.pipeline.importacao import ErroImportacao
from app.services import configuracoes

MODELO = "claude-opus-5-5"
TAMANHO_PARTE = 120  # textos por pedido
CONTEXTO_ANTERIOR = 12  # últimas traduções mandadas como contexto para a parte seguinte

# Preço aproximado do Claude Opus 5.5 em US$ por milhão de tokens (para mostrar uma estimativa).
_PRECO = {"entrada": 4.00, "saida": 20.00, "cache_leitura": 0.20, "cache_escrita": 5.00}

NOMES_IDIOMAS = {"ja": "japonês", "ko": "coreano", "zh": "chinês", "en": "inglês"}

INSTRUCOES = """\
Você é um tradutor profissional de mangás, manhwas e manhuas para o português brasileiro.
Você recebe os textos de um capítulo, lidos por OCR dos balões e das áreas de texto das páginas,
na ordem de leitura, e devolve a tradução de cada um.

Como traduzir:
- Escreva em português brasileiro natural, como numa boa edição publicada no Brasil. Diálogos
  informais soam informais; personagens formais soam formais. Preserve o tom, a emoção e a
  personalidade de quem fala.
- Use exatamente as traduções do glossário da obra para os nomes e termos listados nele.
- Mantenha honoríficos japoneses e coreanos quando aparecem no original (por exemplo -san, -kun,
  -chan, -sama, senpai, -nim, oppa, unnie, hyung, noona, sunbae).
- Adapte expressões idiomáticas e piadas para um equivalente natural em português, sem perder o
  sentido; não traduza palavra por palavra.
- Onomatopeias e efeitos sonoros viram equivalentes usados em quadrinhos brasileiros.
- A tradução precisa caber no mesmo balão: mantenha um tamanho parecido com o do original e
  não acrescente notas, explicações ou colchetes.
- Se o original estiver todo em letras maiúsculas (comum em quadrinhos em inglês), escreva a
  tradução também em maiúsculas.
- O OCR pode ter errado letras: entenda o texto pelo contexto e traduza o sentido correto.
- Textos que não fazem parte da história (marca d'água de site, endereço de internet, créditos de
  grupo de tradução) devem ser devolvidos exatamente como vieram, sem traduzir.
- Uma fala pode continuar no balão seguinte: use os textos vizinhos como contexto.

Glossário:
- Em "novos_termos", sugira nomes próprios (personagens, lugares, organizações), títulos,
  técnicas e termos recorrentes deste trecho que ainda não estão no glossário, com a tradução que
  você usou. Não repita termos que já estão no glossário. Se não houver nenhum, devolva uma lista vazia.

Responda apenas no formato pedido, com exatamente uma tradução para cada id recebido.
"""

ESQUEMA_RESPOSTA = {
    "type": "object",
    "properties": {
        "traducoes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "traducao": {"type": "string"},
                },
                "required": ["id", "traducao"],
                "additionalProperties": False,
            },
        },
        "novos_termos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "original": {"type": "string"},
                    "traducao": {"type": "string"},
                    "observacao": {"type": "string"},
                },
                "required": ["original", "traducao", "observacao"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["traducoes", "novos_termos"],
    "additionalProperties": False,
}


@dataclass
class TextoParaTraduzir:
    id: int
    pagina: int  # número da página no capítulo
    texto: str


@dataclass
class TermoGlossario:
    original: str
    traducao: str
    observacao: str = ""


@dataclass
class Uso:
    entrada: int = 0
    saida: int = 0
    cache_leitura: int = 0
    cache_escrita: int = 0

    def somar(self, outro: "Uso") -> None:
        self.entrada += outro.entrada
        self.saida += outro.saida
        self.cache_leitura += outro.cache_leitura
        self.cache_escrita += outro.cache_escrita

    @property
    def custo_dolares(self) -> float:
        return (
            self.entrada * _PRECO["entrada"]
            + self.saida * _PRECO["saida"]
            + self.cache_leitura * _PRECO["cache_leitura"]
            + self.cache_escrita * _PRECO["cache_escrita"]
        ) / 1_000_000


@dataclass
class ResultadoParte:
    traducoes: dict[int, str]
    novos_termos: list[TermoGlossario] = field(default_factory=list)
    uso: Uso = field(default_factory=Uso)


# ---------- Montagem do pedido (sem rede; fácil de testar) ----------

def montar_contexto_da_obra(titulo: str, idioma: str, glossario: list[TermoGlossario]) -> str:
    linhas = [f"Obra: {titulo}", f"Idioma do texto original: {NOMES_IDIOMAS.get(idioma, idioma)}", ""]
    if glossario:
        linhas.append("Glossário da obra (use exatamente estas traduções):")
        for termo in sorted(glossario, key=lambda t: t.original.lower()):
            obs = f" ({termo.observacao})" if termo.observacao else ""
            linhas.append(f"- {termo.original} → {termo.traducao}{obs}")
    else:
        linhas.append("Glossário da obra: ainda vazio.")
    return "\n".join(linhas)


def montar_pedido(textos: list[TextoParaTraduzir], contexto_anterior: list[tuple[str, str]]) -> str:
    partes = []
    if contexto_anterior:
        partes.append("Trecho anterior, já traduzido (só para contexto, não traduza de novo):")
        partes.extend(f"- {original} → {traducao}" for original, traducao in contexto_anterior)
        partes.append("")
    partes.append("Traduza estes textos (formato: [id] texto), agrupados por página:")
    pagina_atual = None
    for texto in textos:
        if texto.pagina != pagina_atual:
            pagina_atual = texto.pagina
            partes.append(f"\nPágina {pagina_atual}")
        partes.append(f"[{texto.id}] {texto.texto}")
    return "\n".join(partes)


def dividir_em_partes(textos: list[TextoParaTraduzir], tamanho: int) -> list[list[TextoParaTraduzir]]:
    return [textos[i : i + tamanho] for i in range(0, len(textos), tamanho)]


def interpretar_resposta(dados: dict, ids_pedidos: set[int], glossario: list[TermoGlossario]) -> ResultadoParte:
    traducoes = {
        int(item["id"]): item["traducao"].strip()
        for item in dados.get("traducoes", [])
        if int(item["id"]) in ids_pedidos and item["traducao"].strip()
    }
    ja_existem = {t.original.strip().lower() for t in glossario}
    novos: list[TermoGlossario] = []
    for item in dados.get("novos_termos", []):
        original = item["original"].strip()
        traducao = item["traducao"].strip()
        if not original or not traducao or original.lower() in ja_existem:
            continue
        ja_existem.add(original.lower())
        novos.append(TermoGlossario(original[:200], traducao[:200], item.get("observacao", "").strip()[:500]))
    return ResultadoParte(traducoes=traducoes, novos_termos=novos)


# ---------- Chamada à API ----------

def criar_cliente() -> anthropic.Anthropic:
    """Usa a chave salva no app; sem ela, o SDK procura no computador
    (variável ANTHROPIC_API_KEY ou login feito com `ant auth login`)."""
    chave = configuracoes.chave_salva()
    return anthropic.Anthropic(api_key=chave) if chave else anthropic.Anthropic()


def _erro_amigavel(erro: Exception) -> ErroImportacao:
    if isinstance(erro, anthropic.AuthenticationError):
        return ErroImportacao("A chave de acesso do Claude não foi aceita. Confira a chave nas Configurações.")
    if isinstance(erro, anthropic.PermissionDeniedError):
        return ErroImportacao("A chave de acesso não tem permissão para usar o Claude. Confira a conta da Anthropic.")
    if isinstance(erro, anthropic.RateLimitError):
        return ErroImportacao("O Claude recebeu pedidos demais em pouco tempo. Espere um minuto e tente de novo.")
    if isinstance(erro, anthropic.BadRequestError):
        if "credit balance" in str(erro).lower():
            return ErroImportacao(
                "A conta da Anthropic está sem créditos. Adicione créditos em platform.claude.com "
                "(Billing) e tente de novo."
            )
        return ErroImportacao(f"O Claude não aceitou o pedido: {erro.message}")
    if isinstance(erro, anthropic.APIStatusError):
        if erro.status_code >= 500:
            return ErroImportacao("O serviço do Claude está com instabilidade. Tente de novo daqui a pouco.")
        return ErroImportacao(f"O Claude respondeu com erro ({erro.status_code}). Tente de novo.")
    if isinstance(erro, anthropic.APIConnectionError):
        return ErroImportacao("Não consegui falar com o Claude. Confira a conexão com a internet.")
    if "authentication" in str(erro).lower() or "api_key" in str(erro).lower():
        return ErroImportacao(
            "O app ainda não tem a chave de acesso do Claude. Coloque a chave nas Configurações."
        )
    return ErroImportacao("Aconteceu um erro inesperado ao falar com o Claude. Tente de novo.")


def chamar_modelo(contexto_da_obra: str, pedido: str) -> tuple[dict, Uso]:
    """Faz um pedido ao Claude e devolve (JSON da resposta, uso de tokens)."""
    try:
        cliente = criar_cliente()
        with cliente.beta.messages.stream(
            model=MODELO,
            max_tokens=64000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": ESQUEMA_RESPOSTA},
            },
            system=[
                {"type": "text", "text": INSTRUCOES},
                # O cache cobre as instruções e o glossário (iguais entre as partes do capítulo).
                {"type": "text", "text": contexto_da_obra, "cache_control": {"type": "ephemeral"}},
            ],
            messages=[{"role": "user", "content": pedido}],
        ) as fluxo:
            resposta = fluxo.get_final_message()
    except anthropic.AnthropicError as erro:
        raise _erro_amigavel(erro) from erro

    if resposta.stop_reason == "refusal":
        raise ErroImportacao(
            "O Claude se recusou a traduzir este trecho. Confira os textos do capítulo na revisão."
        )
    if resposta.stop_reason == "max_tokens":
        raise ErroImportacao("A resposta do Claude ficou grande demais. Tente traduzir de novo.")

    texto = next((b.text for b in resposta.content if b.type == "text"), "")
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError as erro:
        raise ErroImportacao("A resposta do Claude veio num formato inesperado. Tente de novo.") from erro

    uso = resposta.usage
    return dados, Uso(
        entrada=uso.input_tokens or 0,
        saida=uso.output_tokens or 0,
        cache_leitura=getattr(uso, "cache_read_input_tokens", 0) or 0,
        cache_escrita=getattr(uso, "cache_creation_input_tokens", 0) or 0,
    )


def testar_conexao() -> str:
    """Confere se a credencial é aceita (consulta os dados do modelo, o que não gasta créditos)."""
    try:
        criar_cliente().models.retrieve(MODELO)
    except anthropic.AnthropicError as erro:
        raise _erro_amigavel(erro) from erro
    return "Conexão com o Claude funcionando!"
