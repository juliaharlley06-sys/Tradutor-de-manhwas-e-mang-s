import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ErroApi } from "../api/cliente";
import { chaves, useApagarCapitulo, useApagarObra, useObra, useRenomearObra } from "../api/consultas";
import type { CapituloResumo } from "../api/tipos";
import { Botao, BotaoIcone, classesBotao } from "../components/Botao";
import { Capa } from "../components/Capa";
import { DialogoConfirmar } from "../components/DialogoConfirmar";
import { DialogoTitulo } from "../components/DialogoTitulo";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeFechar, IconeLapis, IconeLixeira, IconeMais, IconeVoltar } from "../components/Icones";
import { ImportarCapitulo } from "../components/ImportarCapitulo";
import { Layout, TituloSecao } from "../components/Layout";
import { formatarNumero, plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Obra() {
  const id = Number(useParams().id);
  const obra = useObra(id);
  const navegar = useNavigate();
  const clienteQuery = useQueryClient();

  const renomear = useRenomearObra(id);
  const apagarObra = useApagarObra();
  const apagarCapitulo = useApagarCapitulo(id);

  const [renomeando, setRenomeando] = useState(false);
  const [confirmarApagarObra, setConfirmarApagarObra] = useState(false);
  const [capituloParaApagar, setCapituloParaApagar] = useState<CapituloResumo | null>(null);
  const [importando, setImportando] = useState(false);
  const [importadoId, setImportadoId] = useState<number | null>(null);
  useTituloDaAba(obra.data?.titulo);

  const atualizar = () => {
    clienteQuery.invalidateQueries({ queryKey: chaves.obra(id) });
    clienteQuery.invalidateQueries({ queryKey: chaves.obras });
  };

  if (obra.isPending) {
    return (
      <Layout>
        <Carregando texto="Abrindo a obra…" />
      </Layout>
    );
  }

  if (obra.isError) {
    // 404: não existe; 422: endereço com id inválido (ex.: /obras/abc)
    const naoExiste = obra.error instanceof ErroApi && [404, 422].includes(obra.error.status);
    return (
      <Layout>
        <div className="pt-6">
          {naoExiste ? (
            <EstadoComMascote
              humor="preocupado"
              titulo="Não encontrei esta obra"
              acao={
                <Link to="/" className={classesBotao("primario")}>
                  Voltar para a biblioteca
                </Link>
              }
            >
              <p>Talvez ela tenha sido apagada.</p>
            </EstadoComMascote>
          ) : (
            <EstadoErro erro={obra.error} aoTentarDeNovo={() => obra.refetch()} />
          )}
        </div>
      </Layout>
    );
  }

  const dados = obra.data;
  const capitulos = dados.capitulos;
  const importado = capitulos.find((c) => c.id === importadoId);

  return (
    <Layout>
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} />
        Biblioteca
      </Link>

      {/* Cabeçalho da obra */}
      <div className="mt-4 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <div className="flex items-start gap-1">
            <h1 className="font-titulo text-[2.3rem] leading-[1.1] font-semibold break-words text-espresso italic sm:text-[2.8rem]">
              {dados.titulo}
            </h1>
            <BotaoIcone
              aria-label="Renomear obra"
              title="Renomear obra"
              className="mt-1.5"
              onClick={() => {
                renomear.reset();
                setRenomeando(true);
              }}
            >
              <IconeLapis tamanho={18} />
            </BotaoIcone>
          </div>
          <p className="mt-1 text-cacau">{plural(capitulos.length, "capítulo", "capítulos")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Botao variante="primario" onClick={() => setImportando(true)}>
            <IconeMais tamanho={18} />
            Importar capítulo
          </Botao>
        </div>
      </div>

      {/* Aviso de sucesso depois de importar */}
      {importado && (
        <div
          role="status"
          className="mt-6 flex animate-aparecer flex-wrap items-center gap-3 rounded-cartao border border-menta bg-menta/60 px-4 py-3"
        >
          <span aria-hidden="true" className="text-lg">
            ✦
          </span>
          <p className="flex-1 text-espresso">
            <strong className="font-medium">Capítulo {formatarNumero(importado.numero)} importado</strong> com{" "}
            {plural(importado.total_paginas, "página", "páginas")} ♡
          </p>
          <Link to={`/capitulos/${importado.id}`} className={classesBotao("secundario", "sm")}>
            Abrir capítulo
          </Link>
          <BotaoIcone aria-label="Fechar aviso" onClick={() => setImportadoId(null)} className="size-9">
            <IconeFechar tamanho={16} />
          </BotaoIcone>
        </div>
      )}

      {/* Capítulos */}
      <section className="mt-10" aria-labelledby="titulo-capitulos">
        <div id="titulo-capitulos">
          <TituloSecao>Capítulos</TituloSecao>
        </div>

        {capitulos.length === 0 ? (
          <div className="mt-6">
            <EstadoComMascote
              humor="dormindo"
              titulo="Nenhum capítulo por aqui ainda"
              tamanhoMascote={108}
              acao={
                <Botao variante="primario" onClick={() => setImportando(true)}>
                  <IconeMais tamanho={18} />
                  Importar capítulo
                </Botao>
              }
            >
              <p>Traga um arquivo CBZ, ZIP ou PDF, uma pasta de imagens ou um link.</p>
            </EstadoComMascote>
          </div>
        ) : (
          <ol className="mt-5 grid gap-3">
            {capitulos.map((capitulo) => (
              <LinhaCapitulo
                key={capitulo.id}
                capitulo={capitulo}
                destacado={capitulo.id === importadoId}
                aoApagar={() => {
                  apagarCapitulo.reset();
                  setCapituloParaApagar(capitulo);
                }}
              />
            ))}
          </ol>
        )}
      </section>

      {/* Zona de apagar a obra, discreta, no fim da página */}
      <div className="mt-14 flex justify-end border-t border-borda pt-5">
        <Botao
          variante="fantasma"
          tamanho="sm"
          onClick={() => {
            apagarObra.reset();
            setConfirmarApagarObra(true);
          }}
        >
          <IconeLixeira tamanho={16} />
          Apagar obra
        </Botao>
      </div>

      {/* Diálogos */}
      <ImportarCapitulo
        aberto={importando}
        aoFechar={() => setImportando(false)}
        obraId={id}
        numerosExistentes={capitulos.map((c) => c.numero)}
        aoAtualizar={atualizar}
        aoImportar={(capituloId) => {
          setImportando(false);
          setImportadoId(capituloId);
          atualizar();
        }}
      />

      <DialogoTitulo
        aberto={renomeando}
        aoFechar={() => setRenomeando(false)}
        titulo="Renomear obra"
        textoBotao="Salvar nome"
        valorInicial={dados.titulo}
        ocupado={renomear.isPending}
        erro={renomear.error}
        aoSalvar={(titulo) => renomear.mutate(titulo, { onSuccess: () => setRenomeando(false) })}
      />

      <DialogoConfirmar
        aberto={confirmarApagarObra}
        aoFechar={() => setConfirmarApagarObra(false)}
        titulo="Apagar esta obra?"
        textoConfirmar="Apagar obra"
        ocupado={apagarObra.isPending}
        erro={apagarObra.error}
        aoConfirmar={() =>
          apagarObra.mutate(id, {
            onSuccess: () => {
              setConfirmarApagarObra(false);
              navegar("/");
            },
          })
        }
      >
        <p>
          <strong className="font-medium text-espresso">{dados.titulo}</strong> e{" "}
          {capitulos.length === 0 ? "tudo dela" : `os ${plural(capitulos.length, "capítulo", "capítulos")} dela`} vão
          sair da biblioteca. Não dá para desfazer.
        </p>
      </DialogoConfirmar>

      <DialogoConfirmar
        aberto={capituloParaApagar !== null}
        aoFechar={() => setCapituloParaApagar(null)}
        titulo="Apagar este capítulo?"
        textoConfirmar="Apagar capítulo"
        ocupado={apagarCapitulo.isPending}
        erro={apagarCapitulo.error}
        aoConfirmar={() => {
          if (!capituloParaApagar) return;
          const apagadoId = capituloParaApagar.id;
          apagarCapitulo.mutate(apagadoId, {
            onSuccess: () => {
              setCapituloParaApagar(null);
              if (importadoId === apagadoId) setImportadoId(null);
            },
          });
        }}
      >
        {capituloParaApagar && (
          <p>
            O <strong className="font-medium text-espresso">capítulo {formatarNumero(capituloParaApagar.numero)}</strong>{" "}
            e as {plural(capituloParaApagar.total_paginas, "página", "páginas")} dele vão sair da biblioteca. Não dá
            para desfazer.
          </p>
        )}
      </DialogoConfirmar>
    </Layout>
  );
}

function LinhaCapitulo({
  capitulo,
  destacado,
  aoApagar,
}: {
  capitulo: CapituloResumo;
  destacado: boolean;
  aoApagar: () => void;
}) {
  const numero = formatarNumero(capitulo.numero);
  return (
    <li
      className={
        "group flex items-center gap-2 rounded-cartao border bg-white pr-2 shadow-suave transition-colors hover:border-peonia " +
        (destacado ? "border-peonia ring-3 ring-rosa-bebe" : "border-borda")
      }
    >
      <Link
        to={`/capitulos/${capitulo.id}`}
        className="flex min-w-0 flex-1 items-center gap-4 rounded-cartao p-2.5"
        aria-label={`Ler capítulo ${numero}${capitulo.titulo ? `: ${capitulo.titulo}` : ""}`}
      >
        <div className="h-[4.5rem] w-[3.25rem] shrink-0 overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe">
          <Capa url={capitulo.capa_url} alt="" className="size-full" tamanhoIcone={16} />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium text-espresso">
            Capítulo {numero}
            {capitulo.titulo && <span className="font-normal text-cacau"> · {capitulo.titulo}</span>}
          </p>
          <p className="mt-0.5 text-sm text-cacau">{plural(capitulo.total_paginas, "página", "páginas")}</p>
        </div>
        <span
          aria-hidden="true"
          className="hidden rounded-full bg-rosa-bebe px-3.5 py-1.5 text-sm font-medium text-espresso transition-colors group-hover:bg-peonia sm:inline"
        >
          Ler
        </span>
      </Link>
      <BotaoIcone aria-label={`Apagar capítulo ${numero}`} title="Apagar capítulo" onClick={aoApagar}>
        <IconeLixeira tamanho={18} />
      </BotaoIcone>
    </li>
  );
}
