// Uma página do capítulo em tamanho de leitura, por cima da janela "Organizar páginas".
// Fundo liso e nada sobre a arte; "Anterior" e "Próxima" andam pelo capítulo (também com as setas ← →).
import { useLayoutEffect, useRef } from "react";
import type { Pagina } from "../api/tipos";
import { Botao } from "./Botao";
import { Dialogo } from "./Dialogo";
import { IconeAnterior, IconeProximo } from "./Icones";

interface PropsVerPagina {
  /** Na ordem em que estão na grade. */
  paginas: Pagina[];
  /** Qual delas está aberta (0 = a primeira); null = fechada. */
  indice: number | null;
  aoTrocar: (indice: number) => void;
  aoFechar: () => void;
  /** Número da página escolhida na grade, se der para pôr ela depois desta. */
  colocar: number | null;
  aoColocar: () => void;
}

export function VerPagina({ paginas, indice, aoTrocar, aoFechar, colocar, aoColocar }: PropsVerPagina) {
  return (
    <Dialogo
      aberto={indice !== null}
      aoFechar={aoFechar}
      titulo={indice === null ? "" : `Página ${indice + 1} de ${paginas.length}`}
      largura="pagina"
    >
      {indice !== null && (
        <Conteudo
          pagina={paginas[indice]}
          temAnterior={indice > 0}
          temProxima={indice < paginas.length - 1}
          aoAndar={(passo) => aoTrocar(indice + passo)}
          aoFechar={aoFechar}
          colocar={colocar}
          aoColocar={aoColocar}
        />
      )}
    </Dialogo>
  );
}

function Conteudo({
  pagina,
  temAnterior,
  temProxima,
  aoAndar,
  aoFechar,
  colocar,
  aoColocar,
}: {
  pagina: Pagina;
  temAnterior: boolean;
  temProxima: boolean;
  aoAndar: (passo: 1 | -1) => void;
  aoFechar: () => void;
  colocar: number | null;
  aoColocar: () => void;
}) {
  const area = useRef<HTMLDivElement>(null);

  // Cada página começa do alto. O foco fica na página: as setas ↑ ↓ rolam e as ← → trocam.
  useLayoutEffect(() => {
    area.current?.scrollTo(0, 0);
    area.current?.focus();
  }, [pagina.id]);

  return (
    <div
      className="flex min-h-0 flex-1 flex-col"
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" && temAnterior) aoAndar(-1);
        else if (e.key === "ArrowRight" && temProxima) aoAndar(1);
        else return;
        e.preventDefault();
      }}
    >
      <div
        ref={area}
        tabIndex={0}
        role="group"
        aria-label="Página (role para ver o resto)"
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain bg-leitor py-4 focus-visible:-outline-offset-2"
      >
        <img
          key={pagina.id}
          src={pagina.imagem_traduzida_url ?? pagina.imagem_limpa_url ?? pagina.imagem_url}
          width={pagina.largura}
          height={pagina.altura}
          alt=""
          // Como no leitor: nunca estica a página além do tamanho dela.
          style={{ maxWidth: Math.min(pagina.largura, 800) }}
          className="mx-auto block h-auto w-full"
        />
      </div>
      <div className="flex flex-wrap items-center gap-2.5 border-t border-borda px-4 py-3 sm:px-6">
        <Botao variante="secundario" onClick={() => aoAndar(-1)} disabled={!temAnterior}>
          <IconeAnterior tamanho={18} />
          Anterior
        </Botao>
        <Botao variante="secundario" onClick={() => aoAndar(1)} disabled={!temProxima}>
          Próxima
          <IconeProximo tamanho={18} />
        </Botao>
        <div className="ml-auto flex flex-wrap justify-end gap-2.5">
          {colocar !== null && (
            <Botao variante="primario" onClick={aoColocar}>
              Colocar a {colocar} depois desta
            </Botao>
          )}
          {/* No celular basta o X do alto. */}
          <Botao variante="secundario" onClick={aoFechar} className="max-sm:hidden">
            Fechar
          </Botao>
        </div>
      </div>
    </div>
  );
}
