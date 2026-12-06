// O Mochi na tela principal: fica ao lado das obras (no celular, acima delas, menor) com um balão
// de fala que muda conforme o que está acontecendo: o capítulo sendo processado, a fila, um
// capítulo que acabou de ficar pronto ou um "bom dia". Clicar nele mostra outra dica.
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useFila } from "../api/consultas";
import { useModo } from "../api/modo";
import type { Fila } from "../api/tipos";
import { formatarNumero, horaPrevista, plural, textoFalta } from "../utils/formatar";
import { Estrelinha, Mascote, type HumorMascote } from "./Mascote";

const DICAS: ReactNode[] = [
  <>Na página da obra, o botão <strong className="font-medium">Processar</strong> faz tudo sozinho: lê, traduz, limpa e escreve nos balões.</>,
  <>Quer uma capa mais bonita? Na página da obra, clique em <strong className="font-medium">Trocar capa</strong> ♡</>,
  <>Para trazer vários capítulos de uma vez, use <strong className="font-medium">Importar capítulo</strong> e escolha <strong className="font-medium">Vários capítulos</strong>.</>,
  <>Pode fechar o app no meio: a fila continua de onde parou quando você abrir de novo.</>,
  <>Estou torcendo pela sua leitura de hoje ( ˶ᵔ ᵕ ᵔ˶ )</>,
];

/** No site da internet (só para ler): dicas de leitura, nada de processar ou importar. */
const DICAS_NUVEM: ReactNode[] = [
  <>No iPad ou no celular, toque em <strong className="font-medium">Compartilhar</strong> e depois em <strong className="font-medium">Adicionar à Tela de Início</strong>: eu viro um app ♡</>,
  <>Os capítulos novos aparecem aqui sozinhos, assim que ficam prontos no computador.</>,
  <>No fim de cada capítulo tem um botão para ir direto ao próximo.</>,
  <>Na página da obra, dá para ver os capítulos do último ao 1º, se preferir.</>,
  <>Estou torcendo pela sua leitura de hoje ( ˶ᵔ ᵕ ᵔ˶ )</>,
];

interface Recado {
  humor: HumorMascote;
  texto: ReactNode;
  link?: { para: string; rotulo: string };
}

function saudacao(agora: Date, nuvem: boolean): Recado {
  const hora = agora.getHours();
  if (hora < 5) {
    return { humor: "dormindo", texto: <>Já é tarde… Uma última leitura e depois descanse, tá? ♡</> };
  }
  const oi = hora < 12 ? "Bom dia" : hora < 18 ? "Boa tarde" : "Boa noite";
  return {
    humor: "feliz",
    texto: nuvem ? (
      <>{oi}! Que bom ver você por aqui. Escolha uma obra e boa leitura ♡</>
    ) : (
      <>{oi}! Que bom ver você. Escolha uma obra para continuar a leitura ♡</>
    ),
  };
}

/** O que o Mochi diz agora, pelo estado da fila. */
function recadoDaFila(fila: Fila | undefined): Recado | null {
  if (!fila) return null;
  const processando = fila.itens.find((item) => item.estado === "processando");
  const esperando = fila.itens.filter((item) => item.estado === "esperando").length;
  const total = fila.segundos_total;
  const quando = total > 0 ? ` Tudo pronto ${horaPrevista(total)}.` : "";

  if (processando) {
    return {
      humor: "pensando",
      texto: (
        <>
          Estou preparando o <strong className="font-medium">capítulo {formatarNumero(processando.numero)}</strong> de{" "}
          <em className="not-italic font-medium">{processando.obra_titulo}</em>
          {esperando > 0 ? ` e tenho mais ${plural(esperando, "capítulo", "capítulos")} na fila.` : ` (${textoFalta(processando.segundos_estimados)}).`}
          {esperando > 0 && quando}
        </>
      ),
      link: { para: "/fila", rotulo: "Ver a fila" },
    };
  }
  if (esperando > 0) {
    return {
      humor: "feliz",
      texto: <>Tenho {plural(esperando, "capítulo", "capítulos")} esperando na fila.{quando}</>,
      link: { para: "/fila", rotulo: "Ver a fila" },
    };
  }
  const recente = fila.recentes[0];
  if (recente?.estado === "concluida") {
    return {
      humor: "feliz",
      texto: (
        <>
          O <strong className="font-medium">capítulo {formatarNumero(recente.numero)}</strong> de{" "}
          <em className="not-italic font-medium">{recente.obra_titulo}</em> ficou pronto! ( ˶ᵔ ᵕ ᵔ˶ )
        </>
      ),
      link: { para: `/capitulos/${recente.capitulo_id}?versao=traduzida`, rotulo: "Ler agora" },
    };
  }
  return null;
}

export function MochiRecado() {
  const { nuvem } = useModo();
  // No site da internet não há fila: o Mochi só cumprimenta e dá dicas de leitura.
  const fila = useFila(!nuvem);
  const dicas = nuvem ? DICAS_NUVEM : DICAS;
  // null = o recado do momento; um número = a dica escolhida ao clicar no Mochi.
  const [dica, setDica] = useState<number | null>(null);
  const [pulo, setPulo] = useState(0);

  const recado: Recado =
    dica !== null
      ? { humor: "feliz", texto: <>Dica: {dicas[dica]}</> }
      : ((nuvem ? null : recadoDaFila(fila.data)) ?? saudacao(new Date(), nuvem));

  function outraDica() {
    setDica((atual) => (atual === null ? 0 : (atual + 1) % dicas.length));
    setPulo((n) => n + 1);
  }

  return (
    <div className="flex items-center gap-3 lg:flex-col-reverse lg:gap-2">
      <div className="relative shrink-0">
        <button
          type="button"
          onClick={outraDica}
          aria-label="Mochi, o mascote: mostrar uma dica"
          title="Clique para uma dica"
          className="block rounded-full transition-transform duration-200 hover:-rotate-3 active:scale-95"
        >
          {/* A chave nova refaz o pulinho a cada clique */}
          <Mascote
            key={pulo}
            humor={recado.humor}
            tamanho={128}
            pulando={recado.humor !== "dormindo"}
            className="hidden lg:block"
          />
          <Mascote key={`p${pulo}`} humor={recado.humor} tamanho={72} pulando={recado.humor !== "dormindo"} className="lg:hidden" />
        </button>
        {recado.humor !== "dormindo" && (
          <Estrelinha tamanho={16} className="pointer-events-none absolute -top-0.5 -right-1.5 lg:top-1 lg:right-0" />
        )}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-1 left-1/2 -translate-x-1/2 -rotate-3 rounded-lg border-2 border-white bg-pessego px-2 font-fofa text-sm leading-tight font-bold text-espresso shadow-suave lg:text-base"
        >
          Mochi
        </span>
      </div>

      {/* Balão de fala: a ponta aponta para o Mochi (à esquerda no celular, embaixo no computador) */}
      <div className="relative min-w-0 flex-1 rounded-[1.25rem] border border-borda bg-white px-4 py-3 shadow-suave lg:w-full lg:flex-none">
        <span
          aria-hidden="true"
          className="absolute top-1/2 -left-[7px] size-3 -translate-y-1/2 rotate-45 border-b border-l border-borda bg-white lg:hidden"
        />
        <span
          aria-hidden="true"
          className="absolute -bottom-[7px] left-1/2 hidden size-3 -translate-x-1/2 rotate-45 border-r border-b border-borda bg-white lg:block"
        />
        <p aria-live="polite" className="text-[0.88rem] leading-relaxed text-espresso">
          {recado.texto}
        </p>
        {recado.link && (
          <Link
            to={recado.link.para}
            className="mt-1.5 inline-flex items-center gap-1 rounded-full text-[0.82rem] font-medium text-rosa-escuro underline-offset-2 hover:underline"
          >
            {recado.link.rotulo} <span aria-hidden="true">›</span>
          </Link>
        )}
      </div>
    </div>
  );
}
