import { useAbrirPasta, useEmPortugues, useOpcoes } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { acaoDaObra, nomeDaParte, PARTES_DELA, quaisCapitulos } from "../utils/leitura";
import { useAnotar } from "../utils/useAnotar";
import { avisarErro } from "./AvisoApagado";
import { IconeBaixar, IconeLink, IconeLivro, IconeMaisAcoes, IconePasta, IconeProcurar, IconeSair } from "./Icones";
import type { Janela } from "./JanelasDaObra";
import { Menu, type ItemMenu } from "./Menu";

/** Os itens de "Mudar de parte": as que ela pode escolher e, se ela já escolheu uma, devolver a escolha ao app. */
export function usePartes(obra: ObraResumo): ItemMenu[] {
  const { mudarDeParte } = useAnotar();
  const { situacao, situacao_escolhida } = obra.leitura;
  return [
    ...PARTES_DELA.filter((parte) => parte !== situacao).map((parte) => ({
      rotulo: nomeDaParte(parte),
      aoEscolher: () => mudarDeParte(obra, parte).catch(avisarErro),
    })),
    ...(situacao_escolhida
      ? [
          {
            rotulo: "O app decide",
            dica: "Pelo que você leu e pelo que já saiu.",
            aoEscolher: () => mudarDeParte(obra, null).catch(avisarErro),
          },
        ]
      : []),
  ];
}

/** O "⋯" de uma obra da lista: tudo o que não é a ação principal dela. */
export function MenuDaObra({ obra, aoAbrir }: { obra: ObraResumo; aoAbrir: (janela: Janela) => void }) {
  const { leitura } = obra;
  const opcoes = useOpcoes().data;
  const buscaEmPortugues = useEmPortugues().data?.instalado === true && acaoDaObra(obra) !== "portugues";
  const abrirPasta = useAbrirPasta();
  const partes = usePartes(obra);

  return (
    <Menu
      rotulo={`Mais ações de ${obra.titulo}`}
      title="Mais ações"
      conteudo={<IconeMaisAcoes tamanho={20} />}
      classeBotao="w-9"
      itens={[
        { rotulo: "Li até...", icone: <IconeLivro tamanho={17} />, aoEscolher: () => aoAbrir("li") },
        ...(leitura.para_baixar && acaoDaObra(obra) !== "baixar"
          ? [
              {
                rotulo: `Baixar ${quaisCapitulos(leitura.para_baixar)}`,
                icone: <IconeBaixar tamanho={17} />,
                aoEscolher: () => aoAbrir("baixar"),
              },
            ]
          : []),
        ...(buscaEmPortugues
          ? [
              {
                rotulo: "Buscar em português",
                icone: <IconeProcurar tamanho={17} />,
                dica: "Os capítulos que já existem, sem precisar traduzir.",
                aoEscolher: () => aoAbrir("portugues"),
              },
            ]
          : []),
        ...(leitura.site_url
          ? [
              {
                rotulo: "Abrir o site",
                icone: <IconeSair tamanho={17} />,
                dica: leitura.site_nome ?? undefined,
                aoEscolher: () => window.open(leitura.site_url!, "_blank", "noreferrer"),
              },
            ]
          : []),
        ...(opcoes?.pasta_automatica !== false
          ? [
              {
                rotulo: "Abrir a pasta",
                icone: <IconePasta tamanho={17} />,
                dica: "O capítulo que você salvar nela entra sozinho.",
                aoEscolher: () => abrirPasta.mutate(obra.id, { onError: avisarErro }),
              },
            ]
          : []),
        { tipo: "separador" },
        { tipo: "titulo", rotulo: "Mudar de parte" },
        ...partes,
        { tipo: "separador" },
        {
          rotulo: leitura.site_url ? "Trocar o link do site" : "Colocar o link do site",
          icone: <IconeLink tamanho={17} />,
          aoEscolher: () => aoAbrir("link"),
        },
        {
          rotulo: leitura.catalogo ? "Não é esta obra?" : "Qual é esta obra?",
          icone: <IconeProcurar tamanho={17} />,
          dica: leitura.catalogo ? `Para mim, ela é ${leitura.catalogo.titulo}.` : "Para eu saber se ela já terminou.",
          aoEscolher: () => aoAbrir("qual"),
        },
      ]}
    />
  );
}
