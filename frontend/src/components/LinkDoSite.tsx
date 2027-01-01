// O link da página da obra no site de onde ela tira os capítulos. Com ele, a lista abre o site direto no lugar certo, e o
// app vê quantos capítulos já saíram.
import { useId, useState } from "react";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import { useMudarLista, useSites } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { Botao } from "./Botao";
import { CampoTexto } from "./Campo";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { IconeSair } from "./Icones";

interface PropsLinkDoSite {
  obra: ObraResumo;
  aberto: boolean;
  aoFechar: () => void;
}

export function LinkDoSite({ obra, aberto, aoFechar }: PropsLinkDoSite) {
  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="O link do site" descricao={obra.titulo}>
      <Formulario obra={obra} aoFechar={aoFechar} />
    </Dialogo>
  );
}

function Formulario({ obra, aoFechar }: { obra: ObraResumo; aoFechar: () => void }) {
  const mudar = useMudarLista();
  const antes = obra.leitura.site_url ?? "";
  const [link, setLink] = useState(antes);
  const id = useId();
  const salvar = (site_url: string | null) => mudar.mutate({ obraId: obra.id, site_url }, { onSuccess: aoFechar });
  // 422: o que ela colou não é um link (a mensagem fica no campo).
  const recusado = mudar.error instanceof ErroApi && mudar.error.status === 422;

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        if (link.trim()) salvar(link.trim());
      }}
    >
      <CampoTexto
        id={id}
        rotulo="Página da obra"
        type="url"
        inputMode="url"
        value={link}
        onChange={(e) => {
          setLink(e.target.value);
          if (mudar.isError) mudar.reset();
        }}
        onFocus={(e) => e.target.select()}
        placeholder="https://…"
        autoComplete="off"
        spellCheck={false}
        data-autofocus
        ajuda="Abra a obra no site de onde você pega os capítulos, copie o endereço lá em cima e cole aqui."
        erro={recusado ? mensagemDeErro(mudar.error) : undefined}
      />
      <MeusSites />
      {mudar.isError && !recusado && <AvisoErro>{mensagemDeErro(mudar.error)}</AvisoErro>}
      <RodapeDialogo>
        {antes && (
          <Botao variante="fantasma" className="mr-auto" onClick={() => salvar(null)} disabled={mudar.isPending}>
            Tirar o link
          </Botao>
        )}
        <Botao variante="secundario" onClick={aoFechar}>
          Cancelar
        </Botao>
        <Botao variante="primario" type="submit" disabled={mudar.isPending || !link.trim()}>
          {mudar.isPending ? "Salvando…" : "Salvar o link"}
        </Botao>
      </RodapeDialogo>
    </form>
  );
}

/** Os sites da lista dela, para procurar a obra sem sair daqui. */
function MeusSites() {
  const sites = useSites().data ?? [];
  if (sites.length === 0) return null;
  return (
    <div className="mt-4">
      <p className="text-[0.8rem] text-cacau">Abrir um dos seus sites para procurar:</p>
      {/* A folga em volta é do contorno do foco. */}
      <ul className="-mx-1 mt-0.5 flex max-h-28 flex-wrap gap-1.5 overflow-y-auto p-1">
        {sites.map((site) => (
          <li key={site.id} className="max-w-full">
            <a
              href={site.url}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 rounded-full border border-borda bg-white px-3 py-1 text-sm text-espresso transition-colors hover:border-peonia hover:bg-rosa-bebe"
            >
              <span className="truncate">{site.nome}</span>
              <IconeSair tamanho={13} className="shrink-0 text-rosa-escuro" />
              <span className="sr-only">(abre em outra aba)</span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
