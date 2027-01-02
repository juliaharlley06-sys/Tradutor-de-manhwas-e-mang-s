import { Link } from "react-router-dom";
import { useOpcoes } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { plural } from "../utils/formatar";
import { acaoDaObra, oQueBuscar } from "../utils/leitura";
import { Botao, classesBotao } from "./Botao";
import {
  IconeBaixar,
  IconeCoracao,
  IconeFila,
  IconeLink,
  IconeLivro,
  IconeProcessar,
  IconeProcurar,
  IconeSair,
} from "./Icones";
import type { Janela } from "./JanelasDaObra";

interface PropsAcao {
  obra: ObraResumo;
  aoAbrir: (janela: Janela) => void;
  /** Capítulos desta obra na fila. */
  naFila?: number;
  /** Na página da própria obra, não há para onde levar: "Processar", "Parecidas" e "Buscar em português" já estão ali. */
  naPagina?: boolean;
}

/** O botão do que faz sentido agora: baixar os novos, dizer até onde leu, buscar mais no site… Um só por obra. */
export function AcaoDaObra({ obra, aoAbrir, naFila = 0, naPagina = false }: PropsAcao) {
  const { leitura } = obra;
  const comBusca = useOpcoes().data?.catalogo !== false;
  const acao = acaoDaObra(obra);
  // Rosa só quando há algo esperando por ela; o que ela deixou parado não chama a atenção.
  const variante = leitura.situacao === "tempo" ? "secundario" : "primario";

  switch (acao) {
    case "baixar": {
      const { quantos } = leitura.para_baixar!;
      return (
        <Botao variante={variante} tamanho="sm" onClick={() => aoAbrir("baixar")}>
          <IconeBaixar tamanho={17} />
          {quantos === 1 ? "Baixar o novo" : `Baixar os ${quantos} novos`}
        </Botao>
      );
    }
    case "li":
      return (
        <Botao variante={variante} tamanho="sm" onClick={() => aoAbrir("li")}>
          <IconeLivro tamanho={17} />
          Li até...
        </Botao>
      );
    case "preparar":
      if (naPagina) return null;
      return naFila > 0 ? (
        <Link to="/fila" className={classesBotao("secundario", "sm")}>
          <IconeFila tamanho={17} className="motion-safe:animate-brilho" />
          Ver na fila
        </Link>
      ) : (
        <Link to={`/obras/${obra.id}`} className={classesBotao("secundario", "sm")}>
          <IconeProcessar tamanho={17} />
          Traduzir {plural(leitura.em_preparo, "capítulo", "capítulos")}
        </Link>
      );
    case "portugues":
      if (naPagina) return null;
      return (
        <Botao variante="secundario" tamanho="sm" onClick={() => aoAbrir("portugues")}>
          <IconeProcurar tamanho={17} />
          Buscar em português
        </Botao>
      );
    case "buscar":
      return (
        <a
          href={leitura.site_url!}
          target="_blank"
          rel="noreferrer"
          title={leitura.site_nome ?? undefined}
          className={classesBotao("secundario", "sm")}
        >
          {oQueBuscar(leitura)}
          <IconeSair tamanho={16} className="text-rosa-escuro" />
          <span className="sr-only">(abre em outra aba)</span>
        </a>
      );
    case "link":
      return (
        <Botao variante="secundario" tamanho="sm" onClick={() => aoAbrir("link")}>
          <IconeLink tamanho={16} className="text-rosa-escuro" />
          Colocar o link do site
        </Botao>
      );
    case "parecidas":
      if (naPagina || !comBusca) return null;
      return (
        <Link to={`/obras/${obra.id}#parecidas`} className={classesBotao("secundario", "sm")}>
          <IconeCoracao tamanho={16} className="text-rosa-escuro" />
          Ver parecidas
        </Link>
      );
    default:
      return null;
  }
}
