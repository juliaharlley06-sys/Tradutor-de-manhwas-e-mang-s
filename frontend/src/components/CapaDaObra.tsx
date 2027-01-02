// Capa da obra no painel dela: mostra a capa atual e deixa trocar por uma imagem do computador
// (clicando ou arrastando a imagem para cima da capa). Com uma capa escolhida, dá para voltar à
// original (a que o app achou no catálogo ou na busca de capítulos).
import { useRef, useState, type DragEvent } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useTrocarCapa, useVoltarCapaOriginal } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { Capa } from "./Capa";
import { IconeImagem, IconeRecomecar } from "./Icones";

const TIPOS_ACEITOS = ["image/png", "image/jpeg", "image/webp", "image/gif", "image/bmp"];
const TAMANHO_MAXIMO = 25 * 1024 * 1024;

/** Só reage a arquivos sendo arrastados (não a textos ou links da própria página). */
const temArquivo = (e: DragEvent) => Array.from(e.dataTransfer.types).includes("Files");

export function CapaDaObra({ obra, aoErro }: { obra: ObraResumo; aoErro: (mensagem: string | null) => void }) {
  const trocar = useTrocarCapa(obra.id);
  const voltar = useVoltarCapaOriginal(obra.id);
  const entrada = useRef<HTMLInputElement>(null);
  const [arrastando, setArrastando] = useState(false);
  const [recado, setRecado] = useState("");
  const ocupado = trocar.isPending || voltar.isPending;

  function escolher() {
    if (!ocupado) entrada.current?.click();
  }

  function enviar(arquivo: File | undefined) {
    if (!arquivo || ocupado) return;
    aoErro(null);
    setRecado("");
    if (arquivo.type && !TIPOS_ACEITOS.includes(arquivo.type)) {
      aoErro("Esse arquivo não é uma imagem que eu consiga usar. Escolha uma PNG, JPEG, WEBP, GIF ou BMP.");
      return;
    }
    if (arquivo.size > TAMANHO_MAXIMO) {
      aoErro("Essa imagem é grande demais (o máximo é 25 MB). Tente uma menor.");
      return;
    }
    trocar.mutate(arquivo, {
      onSuccess: () => setRecado("Capa trocada ♡"),
      onError: (erro) => aoErro(mensagemDeErro(erro)),
    });
  }

  function voltarOriginal() {
    aoErro(null);
    setRecado("");
    voltar.mutate(undefined, {
      onSuccess: () => setRecado("A capa voltou a ser a original."),
      onError: (erro) => aoErro(mensagemDeErro(erro)),
    });
  }

  return (
    <div className="flex w-28 shrink-0 flex-col items-center sm:w-36">
      {/* A capa também aceita clique e "arrastar e soltar"; o botão abaixo é o caminho pelo teclado. */}
      <div
        aria-hidden="true"
        onClick={escolher}
        onDragEnter={(e) => {
          if (!temArquivo(e)) return;
          e.preventDefault();
          setArrastando(true);
        }}
        onDragOver={(e) => {
          if (!temArquivo(e)) return;
          e.preventDefault();
          e.dataTransfer.dropEffect = "copy";
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setArrastando(false);
        }}
        onDrop={(e) => {
          if (!temArquivo(e)) return;
          e.preventDefault();
          setArrastando(false);
          enviar(e.dataTransfer.files[0]);
        }}
        title="Clique ou arraste uma imagem para trocar a capa"
        className={
          "group relative aspect-[3/4] w-full cursor-pointer overflow-hidden rounded-cartao border bg-rosa-bebe shadow-suave " +
          "transition-[border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:shadow-elevada " +
          (arrastando ? "border-rosa-escuro ring-3 ring-peonia" : "border-borda hover:border-peonia")
        }
      >
        <Capa
          url={obra.capa_url}
          alt=""
          className="size-full"
          tamanhoIcone={28}
          enquadramento={obra.capa_personalizada ? "centro" : "topo"}
        />

        {/* No passar do mouse: um lembrete de que dá para trocar */}
        {!arrastando && !ocupado && (
          <span className="absolute inset-x-2 bottom-2 flex items-center justify-center gap-1 rounded-full bg-white/90 py-1 text-[0.72rem] font-medium text-espresso opacity-0 shadow-suave transition-opacity duration-200 group-hover:opacity-100">
            <IconeImagem tamanho={14} />
            Trocar
          </span>
        )}

        {arrastando && (
          <span className="absolute inset-1.5 flex flex-col items-center justify-center gap-1 rounded-[0.9rem] border-2 border-dashed border-rosa-escuro/70 bg-rosa-bebe/90 px-2 text-center text-[0.8rem] font-medium text-espresso">
            <IconeImagem tamanho={22} className="text-rosa-escuro" />
            Solte a imagem aqui ♡
          </span>
        )}

        {ocupado && (
          <span className="absolute inset-0 flex items-center justify-center bg-creme/75">
            <span className="inline-flex gap-1">
              <span className="size-1.5 rounded-full bg-rosa-escuro/70 motion-safe:animate-brilho" />
              <span className="size-1.5 rounded-full bg-rosa-escuro/70 [animation-delay:200ms] motion-safe:animate-brilho" />
              <span className="size-1.5 rounded-full bg-rosa-escuro/70 [animation-delay:400ms] motion-safe:animate-brilho" />
            </span>
          </span>
        )}
      </div>

      <input
        ref={entrada}
        type="file"
        accept={TIPOS_ACEITOS.join(",")}
        className="hidden"
        tabIndex={-1}
        onChange={(e) => {
          enviar(e.target.files?.[0]);
          e.target.value = ""; // permite escolher a mesma imagem de novo
        }}
      />

      <button
        type="button"
        onClick={escolher}
        disabled={ocupado}
        className="mt-2 inline-flex h-8 items-center gap-1.5 rounded-full px-2 text-[0.8rem] font-medium whitespace-nowrap text-cacau sm:px-3 transition-colors hover:bg-rosa-bebe hover:text-espresso disabled:cursor-not-allowed disabled:opacity-55"
      >
        <IconeImagem tamanho={15} />
        {trocar.isPending ? "Trocando…" : "Trocar capa"}
      </button>
      {obra.capa_personalizada && (
        <button
          type="button"
          onClick={voltarOriginal}
          disabled={ocupado}
          title="Usar de novo a capa original da obra (se eu não a tiver, a do 1º capítulo)"
          className="inline-flex min-h-8 items-center gap-1 rounded-full px-2.5 text-center text-[0.72rem] leading-tight text-rosa-escuro underline-offset-2 transition-colors hover:bg-rosa-bebe hover:underline disabled:cursor-not-allowed disabled:opacity-55"
        >
          <IconeRecomecar tamanho={13} className="shrink-0" />
          {voltar.isPending ? "Voltando…" : "Voltar à original"}
        </button>
      )}
      <span role="status" className="sr-only">
        {recado}
      </span>
    </div>
  );
}
