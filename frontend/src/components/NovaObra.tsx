// "Nova obra": ela escreve o nome, o app acha a obra na internet e ela clica na capa certa. A busca só ajuda: dá para criar
// sem escolher nenhuma, com a busca fora do ar ou desligada.
import { useId, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import { useCriarObra, useOpcoes } from "../api/consultas";
import type { ObraDoCatalogo, ObraResumo } from "../api/tipos";
import { avisarMudanca } from "./AvisoApagado";
import { Botao } from "./Botao";
import { BuscaCatalogo, CreditoBusca, tipoEAno } from "./BuscaCatalogo";
import { CampoTexto } from "./Campo";
import { Capa } from "./Capa";
import { AvisoErro, Dialogo } from "./Dialogo";

interface PropsNovaObra {
  aberto: boolean;
  aoFechar: () => void;
  /** Ela guardou a obra na lista e continua na biblioteca. */
  aoGuardar: (obra: ObraResumo) => void;
}

export function NovaObra({ aberto, aoFechar, aoGuardar }: PropsNovaObra) {
  const comBusca = useOpcoes().data?.catalogo !== false;
  const [criando, setCriando] = useState(false);
  return (
    <Dialogo
      aberto={aberto}
      aoFechar={aoFechar}
      titulo="Nova obra"
      descricao="Como se chama o mangá ou manhwa?"
      bloquearFechamento={criando}
      largura={comBusca ? "medio" : "largo"}
    >
      <Formulario comBusca={comBusca} aoFechar={aoFechar} aoGuardar={aoGuardar} aoCriar={setCriando} />
    </Dialogo>
  );
}

function Formulario({
  comBusca,
  aoFechar,
  aoGuardar,
  aoCriar,
}: Omit<PropsNovaObra, "aberto"> & { comBusca: boolean; aoCriar: (criando: boolean) => void }) {
  const criar = useCriarObra();
  const navegar = useNavigate();
  const [procurado, setProcurado] = useState("");
  const [escolhida, setEscolhida] = useState<ObraDoCatalogo | null>(null);
  /** O nome na biblioteca dela, depois de escolher (vem o da internet, e ela troca se quiser). */
  const [nome, setNome] = useState("");
  const [tocado, setTocado] = useState(false);
  const [depois, setDepois] = useState<"abrir" | "guardar">("abrir");
  const id = useId();
  const titulo = (escolhida ? nome : procurado).trim();
  const erroDoNome = tocado && !titulo ? "Escreva um nome para a obra." : undefined;

  function salvar(oQueFazer: "abrir" | "guardar", semEscolhida = false) {
    setTocado(true);
    if (!titulo || criar.isPending) return;
    setDepois(oQueFazer);
    aoCriar(true);
    criar.mutate(
      { titulo, serie_id: semEscolhida ? undefined : escolhida?.serie_id },
      {
        onSuccess: (obra) => {
          aoFechar();
          if (oQueFazer === "abrir") return navegar(`/obras/${obra.id}`);
          avisarMudanca({ texto: `${obra.titulo} está guardada em “Quero ler” ♡`, obraId: obra.id });
          aoGuardar(obra);
        },
        onSettled: () => aoCriar(false),
      },
    );
  }

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        salvar("abrir");
      }}
    >
      {escolhida ? (
        <div className="flex flex-wrap items-start gap-x-5 gap-y-4">
          <div className="aspect-[3/4] w-24 shrink-0 overflow-hidden rounded-miniatura border border-borda shadow-suave">
            <Capa url={escolhida.capa_url} alt="" className="size-full" enquadramento="centro" tamanhoIcone={22} />
          </div>
          <div className="min-w-56 flex-1">
            <p className="font-medium text-espresso">{escolhida.titulo}</p>
            <p className="mt-0.5 text-sm text-cacau">
              {tipoEAno(escolhida)}
              {tipoEAno(escolhida) && <span aria-hidden="true"> · </span>}
              <button
                type="button"
                onClick={() => {
                  criar.reset();
                  setEscolhida(null);
                }}
                className="rounded-sm font-medium text-rosa-escuro underline-offset-2 hover:underline"
              >
                Escolher outra
              </button>
            </p>
            <div className="mt-4">
              <CampoTexto
                key={escolhida.serie_id}
                id={`${id}-nome`}
                rotulo="Nome na sua biblioteca"
                value={nome}
                onChange={(e) => setNome(e.target.value)}
                onFocus={(e) => e.target.select()}
                autoFocus
                maxLength={200}
                autoComplete="off"
                ajuda="Pode trocar pelo nome que você usa, em português."
                erro={erroDoNome}
              />
            </div>
          </div>
        </div>
      ) : (
        <>
          <CampoTexto
            id={id}
            rotulo="Nome da obra"
            value={procurado}
            onChange={(e) => setProcurado(e.target.value)}
            placeholder={comBusca ? "Ex.: The Princess of Stars" : "Ex.: A Princesa das Estrelas"}
            data-autofocus
            autoFocus
            maxLength={200}
            autoComplete="off"
            ajuda={comBusca ? "Em inglês eu acho melhor. Depois dá para pôr o nome que você quiser." : undefined}
            erro={erroDoNome}
          />
          {comBusca && (
            <div className="mt-5">
              <BuscaCatalogo
                nome={procurado}
                aoEscolher={(obra) => {
                  criar.reset();
                  setEscolhida(obra);
                  setNome(obra.titulo);
                  setTocado(false);
                }}
                naoAchou={
                  <p>
                    Não achei nenhuma com esse nome. Tente em inglês, ou crie assim mesmo: dá para procurar de novo depois ♡
                  </p>
                }
                foraDoAr="Ou crie assim mesmo: dá para procurar depois ♡"
              />
              {procurado.trim().length >= 2 && (
                <div className="mt-4">
                  <CreditoBusca />
                </div>
              )}
            </div>
          )}
        </>
      )}

      {criar.isError && (
        <AvisoErro>
          {mensagemDeErro(criar.error)}
          {escolhida && criar.error instanceof ErroApi && criar.error.status === 503 && (
            <button
              type="button"
              onClick={() => salvar(depois, true)}
              className="mt-1.5 block rounded-sm font-medium text-rosa-escuro underline underline-offset-2"
            >
              Criar só com o nome
            </button>
          )}
        </AvisoErro>
      )}

      <div className="mt-6 flex flex-wrap-reverse justify-end gap-2.5">
        <Botao variante="fantasma" onClick={aoFechar} disabled={criar.isPending} className="mr-auto">
          Cancelar
        </Botao>
        <Botao
          variante="secundario"
          onClick={() => salvar("guardar")}
          disabled={criar.isPending}
          title="Fica na lista, para começar outro dia"
        >
          {criar.isPending && depois === "guardar" ? "Guardando…" : "Só guardar em “Quero ler”"}
        </Botao>
        <Botao variante="primario" type="submit" disabled={criar.isPending}>
          {criar.isPending && depois === "abrir" ? "Criando…" : "Criar e abrir"}
        </Botao>
      </div>
    </form>
  );
}
