// O Mochi na tela principal: fica ao lado das obras (no celular, acima delas, menor) com um balão
// de fala que muda conforme o que está acontecendo: o capítulo sendo processado, a fila, um
// capítulo que acabou de ficar pronto ou um "bom dia". Clicar nele mostra outra dica.
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useFila, useMarcarAvisoLido } from "../api/consultas";
import type { Fila } from "../api/tipos";
import { ignorarCliqueDuplo } from "../utils/cliqueDuplo";
import { diaEHora, formatarNumero, horaPrevista, plural, textoFalta } from "../utils/formatar";
import { Botao } from "./Botao";
import { AvisoErro } from "./Dialogo";
import { Estrelinha, Mascote, type HumorMascote } from "./Mascote";

const DICAS: ReactNode[] = [
  <>Na página da obra, o botão <strong className="font-medium">Processar</strong> faz tudo sozinho: lê, traduz, limpa e escreve nos balões.</>,
  <>Quer uma capa mais bonita? Na página da obra, clique em <strong className="font-medium">Trocar capa</strong> ♡</>,
  <>Para trazer vários capítulos de uma vez, use <strong className="font-medium">Importar capítulo</strong> e escolha <strong className="font-medium">Vários capítulos</strong>.</>,
  <>Pode fechar o app no meio: a fila continua de onde parou quando você abrir de novo.</>,
  <>Apagou algo sem querer? Fica guardado por 30 dias: dá para devolver em <strong className="font-medium">Configurações</strong>.</>,
  <>Estou torcendo pela sua leitura de hoje ( ˶ᵔ ᵕ ᵔ˶ )</>,
];

interface Recado {
  humor: HumorMascote;
  texto: ReactNode;
  link?: { para: string; rotulo: string };
}

function saudacao(agora: Date): Recado {
  const hora = agora.getHours();
  if (hora < 5) {
    return { humor: "dormindo", texto: <>Já é tarde… Uma última leitura e depois descanse, tá? ♡</> };
  }
  const oi = hora < 12 ? "Bom dia" : hora < 18 ? "Boa tarde" : "Boa noite";
  return { humor: "feliz", texto: <>{oi}! Que bom ver você. Escolha uma obra para continuar a leitura ♡</> };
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

/** O adesivo com o nome, embaixo dele. */
const NomeDoMochi = () => (
  <span
    aria-hidden="true"
    className="pointer-events-none absolute -bottom-1 left-1/2 -translate-x-1/2 -rotate-3 rounded-lg border-2 border-white bg-pessego px-2 font-fofa text-sm leading-tight font-bold text-espresso shadow-suave lg:text-base"
  >
    Mochi
  </span>
);

/**
 * A biblioteca estava danificada quando o app abriu, e ele voltou sozinho para uma cópia de segurança (feita em `copia`).
 * O Mochi sai do cantinho dele para contar, até ela clicar em "Entendi".
 */
export function MochiRecuperou({ copia }: { copia: string }) {
  const lido = useMarcarAvisoLido();
  return (
    <section aria-labelledby="titulo-recuperada" className="flex max-w-3xl items-start gap-3 max-sm:flex-col sm:items-center sm:gap-6">
      <div className="relative shrink-0 max-sm:self-center">
        <Mascote tamanho={112} />
        <NomeDoMochi />
      </div>
      <div className="relative min-w-0 flex-1 rounded-[1.25rem] border border-borda bg-white px-5 pt-4 pb-5 shadow-suave sm:px-6">
        {/* A ponta do balão aponta para o Mochi (em cima no celular, à esquerda no computador) */}
        <span
          aria-hidden="true"
          className="absolute -top-[7px] left-1/2 size-3 -translate-x-1/2 rotate-45 border-t border-l border-borda bg-white sm:hidden"
        />
        <span
          aria-hidden="true"
          className="absolute top-1/2 -left-[7px] hidden size-3 -translate-y-1/2 rotate-45 border-b border-l border-borda bg-white sm:block"
        />
        <h2 id="titulo-recuperada" className="font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
          Sua biblioteca está a salvo{" "}
          <span aria-hidden="true" className="font-sans text-lg font-normal text-rosa-escuro not-italic">
            ♡
          </span>
        </h2>
        <p className="mt-2 leading-relaxed text-cacau">
          Quando o app abriu, ela estava danificada (acontece quando o computador desliga de repente). Voltei sozinho para
          a cópia de <strong className="font-medium text-espresso">{diaEHora(copia)}</strong>, e vou refazer o que estava
          sendo processado.
        </p>
        <p className="mt-2 leading-relaxed text-espresso">
          Se você colocou algum capítulo depois desse horário, precisa colocar de novo.
        </p>
        <Botao
          variante="primario"
          className="mt-4"
          disabled={lido.isPending}
          onClick={() => lido.mutate(undefined, { onSuccess: ignorarCliqueDuplo })}
        >
          Entendi
        </Botao>
        {lido.isError && <AvisoErro>{mensagemDeErro(lido.error)}</AvisoErro>}
      </div>
    </section>
  );
}

export function MochiRecado() {
  const fila = useFila();
  // null = o recado do momento; um número = a dica escolhida ao clicar no Mochi.
  const [dica, setDica] = useState<number | null>(null);
  const [pulo, setPulo] = useState(0);

  const recado: Recado =
    dica !== null
      ? { humor: "feliz", texto: <>Dica: {DICAS[dica]}</> }
      : (recadoDaFila(fila.data) ?? saudacao(new Date()));

  function outraDica() {
    setDica((atual) => (atual === null ? 0 : (atual + 1) % DICAS.length));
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
        <NomeDoMochi />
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
