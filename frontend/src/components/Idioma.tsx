// Escolha do idioma das páginas da obra (japonês, coreano, chinês ou inglês).
import { useEffect, useId, useState } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useDefinirIdioma } from "../api/consultas";
import type { Idioma } from "../api/tipos";
import { IDIOMAS } from "../utils/idiomas";
import { IconeIdioma, IconeSetaBaixo } from "./Icones";

/** "salvo ♡" que aparece por um instante depois de salvar. */
function useSalvoPorUmInstante(sucesso: boolean, chave: unknown) {
  const [visivel, setVisivel] = useState(false);
  useEffect(() => {
    if (!sucesso) return;
    setVisivel(true);
    const relogio = setTimeout(() => setVisivel(false), 2200);
    return () => clearTimeout(relogio);
  }, [sucesso, chave]);
  return visivel;
}

/**
 * Seletor delicado (uma etiqueta com setinha) para trocar o idioma da obra.
 * Usa o <select> do navegador: funciona bem com teclado e leitores de tela.
 */
export function SeletorIdioma({ obraId, idioma }: { obraId: number; idioma: Idioma }) {
  const definir = useDefinirIdioma(obraId);
  const id = useId();
  const salvo = useSalvoPorUmInstante(definir.isSuccess, definir.submittedAt);

  return (
    <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
      <label htmlFor={id} className="sr-only">
        Idioma das páginas
      </label>
      <span className="relative inline-flex items-center">
        <IconeIdioma tamanho={15} className="pointer-events-none absolute left-3 text-rosa-escuro" />
        <select
          id={id}
          value={idioma}
          disabled={definir.isPending}
          onChange={(e) => definir.mutate(e.target.value as Idioma)}
          title="Idioma das páginas"
          className="h-8 cursor-pointer appearance-none rounded-full border border-borda bg-white pr-8 pl-8 text-sm text-espresso transition-colors hover:border-peonia hover:bg-rosa-bebe disabled:cursor-wait disabled:opacity-60"
        >
          {IDIOMAS.map((opcao) => (
            <option key={opcao.valor} value={opcao.valor}>
              {opcao.rotulo}
            </option>
          ))}
        </select>
        <IconeSetaBaixo tamanho={15} className="pointer-events-none absolute right-2.5 text-cacau" />
      </span>
      <span aria-live="polite" className="text-xs text-rosa-escuro">
        {definir.isPending ? "Salvando…" : salvo ? "salvo ♡" : ""}
      </span>
      {definir.isError && (
        <span role="alert" className="text-xs text-rosa-escuro">
          {mensagemDeErro(definir.error)}
        </span>
      )}
    </span>
  );
}

const classeEtiqueta =
  "inline-flex h-10 items-center rounded-full border-2 border-white px-4 text-sm font-medium text-espresso " +
  "shadow-suave transition-colors";

/** Convite gentil para escolher o idioma, quando a obra ainda não tem um. */
export function ConviteIdioma({ obraId }: { obraId: number }) {
  const definir = useDefinirIdioma(obraId);
  const idTitulo = useId();

  return (
    <section
      aria-labelledby={idTitulo}
      className="mt-6 animate-aparecer rounded-cartao border border-estrela bg-baunilha/80 px-5 py-4"
    >
      <h2 id={idTitulo} className="font-medium text-espresso">
        <span aria-hidden="true" className="mr-1.5 text-rosa-escuro">
          ⋆
        </span>
        Em que idioma estão as páginas?
      </h2>
      <p className="mt-0.5 text-sm text-cacau">O dos capítulos que você baixa do site, antes da tradução. Assim eu sei como ler os textos.</p>
      <div role="group" aria-labelledby={idTitulo} className="mt-3 flex flex-wrap gap-2">
        {IDIOMAS.map((opcao) => (
          <button
            key={opcao.valor}
            type="button"
            disabled={definir.isPending}
            onClick={() => definir.mutate(opcao.valor)}
            className={`${classeEtiqueta} bg-white hover:bg-rosa-bebe disabled:cursor-wait disabled:opacity-60`}
          >
            {opcao.rotulo}
          </button>
        ))}
      </div>
      {definir.isPending && (
        <p role="status" className="mt-2 text-xs text-cacau">
          Salvando…
        </p>
      )}
      {definir.isError && (
        <p role="alert" className="mt-2 text-sm text-rosa-escuro">
          {mensagemDeErro(definir.error)}
        </p>
      )}
    </section>
  );
}

/**
 * Etiquetas de escolha única (botões de rádio do navegador, com setas do teclado).
 * Usada dentro de diálogos, onde a escolha só vale ao confirmar.
 */
export function EscolhaIdioma({
  valor,
  aoEscolher,
  desabilitado = false,
  rotulo = "Idioma das páginas",
}: {
  valor: Idioma | null;
  aoEscolher: (idioma: Idioma) => void;
  desabilitado?: boolean;
  rotulo?: string;
}) {
  const nome = useId();
  return (
    <fieldset disabled={desabilitado}>
      <legend className="sr-only">{rotulo}</legend>
      <div className="grid grid-cols-2 gap-2">
        {IDIOMAS.map((opcao) => {
          const marcado = opcao.valor === valor;
          return (
            <label
              key={opcao.valor}
              className={
                `${classeEtiqueta} cursor-pointer justify-center has-[:focus-visible]:outline-[2.5px] ` +
                "has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-rosa-escuro has-[:focus-visible]:outline-solid " +
                (marcado ? "bg-peonia ring-2 ring-rosa-escuro/60" : "bg-white hover:bg-rosa-bebe")
              }
            >
              <input
                type="radio"
                name={nome}
                value={opcao.valor}
                checked={marcado}
                onChange={() => aoEscolher(opcao.valor)}
                className="sr-only"
              />
              {marcado && (
                <span aria-hidden="true" className="mr-1 text-rosa-escuro">
                  ♡
                </span>
              )}
              {opcao.rotulo}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
