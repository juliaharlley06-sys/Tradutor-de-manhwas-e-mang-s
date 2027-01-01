// "Meus sites": de onde ela pega os capítulos. O site do link de uma obra entra sozinho; ela muda, tira e acrescenta outros,
// sem repetir.
import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import {
  useObras,
  useOlhada,
  useOlharOsSites,
  useOpcoes,
  useSalvarSite,
  useSites,
  useTirarSite,
} from "../api/consultas";
import type { EstadoDoSite, Site } from "../api/tipos";
import { avisarErro, avisarMudanca } from "../components/AvisoApagado";
import { Botao, BotaoIcone } from "../components/Botao";
import { CampoTexto } from "../components/Campo";
import { AvisoErro, Dialogo, RodapeDialogo } from "../components/Dialogo";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeLapis, IconeLixeira, IconeMais, IconeSair } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { classesSelo } from "../components/SeloEstado";
import { diaEHora } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

const ESTADOS: Record<EstadoDoSite, { selo: string; cor: string; explicacao?: string }> = {
  ok: { selo: "vejo os capítulos", cor: "bg-menta" },
  nao_deixa: {
    selo: "não me deixa olhar",
    cor: "bg-pessego",
    explicacao:
      "Este site não deixa programas olharem. Nas obras dele, o número de capítulos é o do MangaUpdates, que é " +
      "aproximado, ou o que você me contar na página da obra.",
  },
  sem_lista: {
    selo: "não achei a lista",
    cor: "bg-baunilha",
    explicacao:
      "Abri a página, mas não achei uma lista de capítulos nela. Em obra de um capítulo só, é assim mesmo. Nas outras, " +
      "confira se o link é o da página da obra.",
  },
  sumiu: {
    selo: "a página sumiu",
    cor: "bg-pessego",
    explicacao: "O link da obra não abre mais. Se o site mudou de endereço, é só trocar aqui, no lápis.",
  },
};

export function Sites() {
  const sites = useSites();
  const [janela, setJanela] = useState<Site | "novo" | null>(null);
  useTituloDaAba("Meus sites");
  const lista = sites.data ?? [];

  const acrescentar = (
    <Botao variante="primario" onClick={() => setJanela("novo")}>
      <IconeMais tamanho={18} />
      Acrescentar site
    </Botao>
  );

  return (
    <Layout poa>
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="max-w-2xl">
          <TituloSecao como="h1">Meus sites</TituloSecao>
          <p className="mt-2 text-cacau">
            De onde você pega os capítulos. O site do link de uma obra entra aqui sozinho, e você pode acrescentar
            outros&nbsp;♡
          </p>
        </div>
        {lista.length > 0 && acrescentar}
      </div>

      <div className="mt-7">
        {sites.isPending && <Carregando texto="Abrindo a lista…" />}

        {sites.isError && <EstadoErro erro={sites.error} aoTentarDeNovo={() => sites.refetch()} />}

        {sites.isSuccess && lista.length === 0 && (
          <EstadoComMascote titulo="Nenhum site ainda" etiqueta="lista novinha" acao={acrescentar}>
            <p>Quando você colocar o link do site numa obra, ele aparece aqui sozinho.</p>
          </EstadoComMascote>
        )}

        {lista.length > 0 && (
          <>
            <Olhada />
            <ul className="mt-5 grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
              {lista.map((site) => (
                <CartaoSite key={site.id} site={site} aoMudar={() => setJanela(site)} />
              ))}
            </ul>
          </>
        )}
      </div>

      <JanelaDoSite janela={janela} aoFechar={() => setJanela(null)} />
    </Layout>
  );
}

/** Quando o app olhou se saiu capítulo novo, e o botão de olhar de novo. */
function Olhada() {
  const ligado = useOpcoes().data?.no_site;
  const olhar = useOlharOsSites();
  const olhando = useOlhada().data?.olhando === true || olhar.isPending;
  const olhadas = (useObras().data ?? []).flatMap((obra) => obra.leitura.no_site?.olhado_em ?? []);

  if (ligado === undefined) return null;
  if (!ligado) {
    return (
      <p className="text-sm text-cacau">
        Não estou olhando se saiu capítulo novo neles. Dá para ligar nas{" "}
        <Link to="/configuracoes" className="font-medium text-rosa-escuro underline underline-offset-2">
          Configurações
        </Link>
        .
      </p>
    );
  }
  const ultima = olhadas.sort().at(-1);
  return (
    <div className="flex min-h-9 flex-wrap items-center gap-x-4 gap-y-2 text-sm text-cacau">
      <p role="status">
        {olhando
          ? "Olhando se saiu capítulo novo…"
          : `Sempre que você abre o app, eu olho se saiu capítulo novo.${ultima ? ` A última vez foi ${diaEHora(ultima)}.` : ""}`}
      </p>
      {!olhando && (
        <Botao tamanho="sm" onClick={() => olhar.mutate(undefined, { onError: avisarErro })}>
          Olhar agora
        </Botao>
      )}
    </div>
  );
}

function CartaoSite({ site, aoMudar }: { site: Site; aoMudar: () => void }) {
  const tirar = useTirarSite();
  const salvar = useSalvarSite();
  const { nome, dominio, url, obras } = site;
  const estado = site.estado && ESTADOS[site.estado];

  return (
    <li className="rounded-cartao border border-borda bg-white py-4 pr-3 pl-5 shadow-suave">
      <div className="flex items-start gap-1">
        <div className="min-w-0 flex-1 pt-1.5">
          <h2 className="text-[1.05rem] leading-snug font-medium">
            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              className="rounded-sm break-words text-espresso underline decoration-peonia-forte underline-offset-3 transition-colors hover:text-rosa-escuro"
            >
              {nome}
              <IconeSair tamanho={14} className="ml-1.5 inline text-rosa-escuro" />
              <span className="sr-only"> (abre em outra aba)</span>
            </a>
          </h2>
          {nome !== dominio && <p className="mt-0.5 text-[0.8rem] break-words text-cacau">{dominio}</p>}
        </div>
        <BotaoIcone aria-label={`Mudar ${nome}`} title="Mudar" onClick={aoMudar}>
          <IconeLapis tamanho={18} />
        </BotaoIcone>
        <BotaoIcone
          aria-label={`Tirar ${nome} da lista`}
          title="Tirar da lista"
          disabled={tirar.isPending}
          onClick={() =>
            tirar.mutate(site.id, {
              onSuccess: () =>
                avisarMudanca({
                  texto: `${nome} saiu da lista.${obras.length > 0 ? " As obras continuam com o link." : ""}`,
                  desfazer: () => salvar.mutateAsync({ url, nome }),
                }),
              onError: avisarErro,
            })
          }
        >
          <IconeLixeira tamanho={18} />
        </BotaoIcone>
      </div>

      <div className="pr-2">
        {estado && (
          <p className="mt-2 text-sm leading-relaxed text-cacau">
            <span className={`${classesSelo} ${estado.cor}`}>{estado.selo}</span>
            {estado.explicacao && <span className="mt-2 block">{estado.explicacao}</span>}
          </p>
        )}
        {obras.length > 0 ? (
          <ul aria-label={`Obras que você pega em ${nome}`} className="mt-3 flex flex-wrap gap-1.5">
            {obras.map((obra) => (
              <li key={obra.id} className="max-w-full">
                <Link
                  to={`/obras/${obra.id}`}
                  title={obra.titulo}
                  className="block truncate rounded-full border border-borda bg-creme px-3 py-1 text-sm text-espresso transition-colors hover:border-peonia hover:bg-rosa-bebe"
                >
                  {obra.titulo}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-cacau">Nenhuma obra sua usa este site por enquanto.</p>
        )}
      </div>
    </li>
  );
}

function JanelaDoSite({ janela, aoFechar }: { janela: Site | "novo" | null; aoFechar: () => void }) {
  const site = janela === "novo" ? null : janela;
  return (
    <Dialogo
      aberto={janela !== null}
      aoFechar={aoFechar}
      titulo={site ? "Mudar o site" : "Acrescentar site"}
      descricao={site ? site.nome : "Mais um lugar de onde pegar capítulos."}
    >
      <Formulario site={site} aoFechar={aoFechar} />
    </Dialogo>
  );
}

function Formulario({ site, aoFechar }: { site: Site | null; aoFechar: () => void }) {
  const salvar = useSalvarSite();
  const [url, setUrl] = useState(site?.url ?? "");
  const [nome, setNome] = useState(site && site.nome !== site.dominio ? site.nome : "");
  const id = useId();
  // 409: já está na lista; 422: não é um link (a mensagem fica no campo).
  const recusado = salvar.error instanceof ErroApi && [409, 422].includes(salvar.error.status);
  const usado = site !== null && site.obras.length > 0;

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        if (!url.trim()) return;
        salvar.mutate(
          { id: site?.id, url: url.trim(), nome: nome.trim() },
          {
            onSuccess: (salvo) => {
              aoFechar();
              if (!site) avisarMudanca({ texto: `${salvo.nome} entrou na sua lista ♡` });
              else if (usado && salvo.dominio !== site.dominio) {
                avisarMudanca({ texto: "Pronto, o link das suas obras mudou junto ♡" });
              }
            },
          },
        );
      }}
    >
      <CampoTexto
        id={`${id}-url`}
        rotulo="Endereço do site"
        type="url"
        inputMode="url"
        value={url}
        onChange={(e) => {
          setUrl(e.target.value);
          if (salvar.isError) salvar.reset();
        }}
        onFocus={(e) => e.target.select()}
        placeholder="https://…"
        autoComplete="off"
        spellCheck={false}
        data-autofocus
        ajuda={
          usado
            ? "Se o site mudou de endereço, troque aqui: o link das suas obras muda junto."
            : "Abra o site no navegador, copie o endereço lá em cima e cole aqui."
        }
        erro={recusado ? mensagemDeErro(salvar.error) : undefined}
      />
      <div className="mt-4">
        <CampoTexto
          id={`${id}-nome`}
          rotulo="Nome"
          opcional
          value={nome}
          onChange={(e) => setNome(e.target.value)}
          maxLength={80}
          autoComplete="off"
          ajuda="Como você quer chamar. Sem nome, fica o endereço."
        />
      </div>
      {salvar.isError && !recusado && <AvisoErro>{mensagemDeErro(salvar.error)}</AvisoErro>}
      <RodapeDialogo>
        <Botao variante="secundario" onClick={aoFechar}>
          Cancelar
        </Botao>
        <Botao variante="primario" type="submit" disabled={salvar.isPending || !url.trim()}>
          {salvar.isPending ? "Guardando…" : site ? "Guardar" : "Acrescentar"}
        </Botao>
      </RodapeDialogo>
    </form>
  );
}
