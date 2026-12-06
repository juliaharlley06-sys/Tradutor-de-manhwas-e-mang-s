import { useState } from "react";
import { IconeLivro } from "./Icones";

interface PropsCapa {
  url: string | null;
  alt: string;
  className?: string;
  /** Tamanho do ícone do marcador de lugar. */
  tamanhoIcone?: number;
  /** Que parte da imagem fica à vista quando ela não tem o formato da moldura (padrão: o topo). */
  enquadramento?: "topo" | "centro";
}

/**
 * Capa de obra ou miniatura de capítulo. Sem imagem (ou se ela falhar),
 * mostra um marcador fofo: rosa bebê com poá miudinho e um livrinho.
 */
export function Capa({ url, alt, className = "", tamanhoIcone = 34, enquadramento = "topo" }: PropsCapa) {
  // Guarda qual endereço falhou: quando a capa muda (endereço novo), tenta mostrar de novo.
  const [falhou, setFalhou] = useState<string | null>(null);

  if (url && falhou !== url) {
    return (
      <img
        src={url}
        alt={alt}
        loading="lazy"
        decoding="async"
        onError={() => setFalhou(url)}
        className={`object-cover ${enquadramento === "centro" ? "object-center" : "object-top"} ${className}`}
      />
    );
  }

  return (
    <div
      role={alt ? "img" : undefined}
      aria-label={alt ? `${alt} (ainda sem imagem)` : undefined}
      aria-hidden={alt ? undefined : true}
      className={`poa-miudo flex items-center justify-center bg-rosa-bebe text-rosa-escuro/80 ${className}`}
    >
      <span className="flex items-center justify-center rounded-full bg-creme/90 p-2.5 shadow-suave">
        <IconeLivro tamanho={tamanhoIcone} strokeWidth={1.6} />
      </span>
    </div>
  );
}
