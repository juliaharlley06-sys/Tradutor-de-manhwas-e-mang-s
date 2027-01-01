// O diário de leitura: um calendário com as capas do que ela leu em cada dia. Enche sozinho com o que ela baixa e com o
// "li até…"; ela só carimba, se quiser. Nada de metas nem de dias seguidos.
import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useDiario } from "../api/consultas";
import type { DiarioDoMes, NotaDoDiario } from "../api/tipos";
import { Botao, BotaoIcone, classesBotao } from "../components/Botao";
import { CalendarioDoMes } from "../components/CalendarioDoMes";
import { Capa } from "../components/Capa";
import { Carimbo, CARIMBOS } from "../components/Carimbos";
import { DiaDoDiario } from "../components/DiaDoDiario";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeAnterior, IconeProximo, IconeVoltar } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { Mascote } from "../components/Mascote";
import { mesDoDia, mesEAno, nomeDoMes, paraDia, somarMeses } from "../utils/datas";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Diario() {
  const hoje = paraDia(new Date());
  const mesDeHoje = mesDoDia(hoje);
  // O mês fica no endereço: quem abre uma obra e volta, volta para ele.
  const [endereco, mudarEndereco] = useSearchParams();
  const pedido = endereco.get("mes") ?? "";
  const mes = /^\d{4}-(0[1-9]|1[0-2])$/.test(pedido) && pedido < mesDeHoje ? pedido : mesDeHoje;
  const diario = useDiario(mes);
  // Até onde dá para voltar. Vem com qualquer mês; o de hoje está sempre na memória.
  const primeiroDia = useDiario(mesDeHoje).data?.primeiro_dia;
  const [diaAberto, setDiaAberto] = useState<string | null>(null);
  useTituloDaAba("Diário");

  const irPara = (novo: string) => mudarEndereco(novo === mesDeHoje ? {} : { mes: novo }, { replace: true });
  // Num dia com várias obras, as que ela leu vêm antes das que só baixou.
  const notas = [...(diario.data?.notas ?? [])].sort((a, b) => +(a.lidos.length === 0) - +(b.lidos.length === 0));
  const doDia = notas.filter((nota) => nota.dia === diaAberto);
  const emBranco = primeiroDia === null;
  const podeVoltar = !!primeiroDia && mes > mesDoDia(primeiroDia);

  return (
    <Layout>
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} />
        Biblioteca
      </Link>
      <div className="mt-4">
        <TituloSecao como="h1">Diário de leitura</TituloSecao>
        <p className="mt-2 text-cacau">Ele enche sozinho com o que você baixa e lê. Se quiser, carimbe o dia ♡</p>
      </div>

      {diario.isError ? (
        <div className="mt-8">
          <EstadoErro erro={diario.error} aoTentarDeNovo={() => diario.refetch()} />
        </div>
      ) : emBranco ? (
        <div className="mt-8">
          <EstadoComMascote
            titulo="Seu diário ainda está em branco"
            etiqueta="folha nova ♡"
            acao={
              <Link to="/" className={classesBotao("primario")}>
                Ir para a biblioteca
              </Link>
            }
          >
            <p>
              Daqui para a frente, cada dia em que você baixar ou ler um capítulo ganha a capa da obra. Pode deixar comigo&nbsp;♡
            </p>
          </EstadoComMascote>
        </div>
      ) : (
        <div className="mt-7 flex flex-col gap-6 lg:flex-row lg:items-start lg:gap-7">
          <section
            aria-labelledby="titulo-mes"
            className="min-w-0 rounded-cartao border border-borda bg-white shadow-suave lg:flex-1"
          >
            <header className="relative flex items-center justify-center gap-2 rounded-t-[calc(var(--radius-cartao)-1px)] bg-rosa-bebe px-3 pt-2.5 pb-3.5">
              <VirarMes pode={podeVoltar} rotulo="Mês anterior" aoVirar={() => irPara(somarMeses(mes, -1))}>
                <IconeAnterior tamanho={20} />
              </VirarMes>
              <h2
                id="titulo-mes"
                aria-live="polite"
                className="min-w-52 text-center font-titulo text-[1.7rem] leading-tight font-semibold text-espresso lining-nums italic sm:min-w-72"
              >
                {mesEAno(mes)}
              </h2>
              <VirarMes pode={mes < mesDeHoje} rotulo="Mês seguinte" aoVirar={() => irPara(somarMeses(mes, 1))}>
                <IconeProximo tamanho={20} />
              </VirarMes>
              {mes !== mesDeHoje && (
                <Botao
                  variante="secundario"
                  tamanho="sm"
                  onClick={() => irPara(mesDeHoje)}
                  className="absolute right-4 max-sm:hidden"
                >
                  Hoje
                </Botao>
              )}
              <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
            </header>
            <CalendarioDoMes
              mes={mes}
              hoje={hoje}
              notas={notas}
              carregando={diario.isPending}
              aoAbrir={setDiaAberto}
            />
          </section>

          {/* O lugar dele fica guardado enquanto carrega: o calendário não muda de tamanho. */}
          <div className="lg:w-64 lg:shrink-0">
            {diario.data ? (
              <ResumoDoMes
                mes={mes}
                atual={mes === mesDeHoje}
                dados={diario.data}
                aoVoltar={podeVoltar ? () => irPara(somarMeses(mes, -1)) : undefined}
              />
            ) : (
              // Só aparece se demorar: virar o mês costuma ser na hora.
              <div className="animate-aparecer [animation-delay:500ms] [animation-fill-mode:both]">
                <Carregando texto="Abrindo o mês…" />
              </div>
            )}
          </div>
        </div>
      )}

      {/* Se a última nota saiu do dia, não há mais o que mostrar. */}
      <DiaDoDiario
        dia={doDia.length > 0 ? diaAberto : null}
        hoje={hoje}
        notas={doDia}
        aoFechar={() => setDiaAberto(null)}
      />
    </Layout>
  );
}

/** Uma das setas do mês. Na ponta ela não some nem perde o foco: só fica apagada. */
const VirarMes = ({
  pode,
  rotulo,
  aoVirar,
  children,
}: {
  pode: boolean;
  rotulo: string;
  aoVirar: () => void;
  children: ReactNode;
}) => (
  <BotaoIcone
    aria-label={rotulo}
    title={rotulo}
    aria-disabled={!pode}
    onClick={pode ? aoVirar : undefined}
    className="hover:bg-white/70 aria-disabled:cursor-default aria-disabled:opacity-30 aria-disabled:hover:bg-transparent"
  >
    {children}
  </BotaoIcone>
);

/** Ao lado do calendário: quanto ela leu no mês, a obra preferida e os carimbos. */
function ResumoDoMes({
  mes,
  atual,
  dados: { notas, resumo },
  aoVoltar,
}: {
  mes: string;
  /** É o mês de hoje. */
  atual: boolean;
  dados: DiarioDoMes;
  /** Vai para o mês anterior, se ele existe no diário. */
  aoVoltar?: () => void;
}) {
  const nome = nomeDoMes(mes);

  if (resumo.dias === 0) {
    return (
      <aside className="flex flex-col items-center px-4 text-center lg:pt-6">
        <Mascote humor={notas.length > 0 ? "pensando" : "dormindo"} tamanho={96} />
        <p className="mt-3 text-sm leading-relaxed text-balance text-cacau">
          {notas.length > 0
            ? "Você baixou capítulos e ainda não me contou se leu. Na biblioteca, é só clicar em “Li até...”\u00a0♡"
            : atual
              ? `Nada em ${nome} por enquanto. O que você ler aparece aqui sozinho\u00a0♡`
              : `${nome[0].toUpperCase()}${nome.slice(1)} ficou em branco, e tudo bem\u00a0♡`}
        </p>
        {notas.length === 0 && aoVoltar && (
          <Botao tamanho="sm" onClick={aoVoltar} className="mt-4">
            Ver {nomeDoMes(somarMeses(mes, -1))}
          </Botao>
        )}
      </aside>
    );
  }

  const preferida = notas.find((nota) => nota.obra_titulo === resumo.preferida);
  const carimbados = CARIMBOS.map((carimbo) => ({
    ...carimbo,
    vezes: notas.filter((nota) => nota.carimbos.includes(carimbo.valor)).length,
  })).filter((carimbo) => carimbo.vezes > 0);

  return (
    <aside aria-labelledby="titulo-resumo" className="grid gap-5 sm:max-lg:grid-cols-2">
      <div>
        <TituloSecao pequeno id="titulo-resumo">
          Seu {nome}
        </TituloSecao>
        <ul className="mt-3 grid grid-cols-2 gap-2.5">
          <Conta numero={resumo.capitulos} nome={resumo.capitulos === 1 ? "capítulo" : "capítulos"} cor="bg-peonia/60" />
          <Conta numero={resumo.dias} nome={resumo.dias === 1 ? "dia de leitura" : "dias de leitura"} cor="bg-azul-bebe" />
          <Conta numero={resumo.obras} nome={resumo.obras === 1 ? "obra" : "obras"} cor="bg-lavanda" />
          {resumo.terminadas > 0 && (
            <Conta
              numero={resumo.terminadas}
              nome={resumo.terminadas === 1 ? "terminada ♡" : "terminadas ♡"}
              cor="bg-menta"
            />
          )}
        </ul>
      </div>
      {(preferida || carimbados.length > 0) && (
        <div className="grid content-start gap-4 rounded-cartao border border-borda bg-white p-4 shadow-suave">
          {preferida && <Preferida nota={preferida} />}
          {carimbados.length > 0 && (
            <ul aria-label="Carimbos do mês" className="flex flex-wrap items-center gap-x-2 gap-y-2">
              {carimbados.map(({ valor, nome: qual, vezes }) => (
                <li key={valor} title={qual} className="inline-flex items-center gap-1 text-sm text-cacau tabular-nums">
                  <Carimbo qual={valor} tamanho={24} />
                  <span className="sr-only">{qual}:</span>
                  {vezes}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </aside>
  );
}

const Conta = ({ numero, nome, cor }: { numero: number; nome: string; cor: string }) => (
  <li className={`rounded-2xl px-3.5 pt-2 pb-2.5 text-espresso ${cor}`}>
    <span className="block font-titulo text-[2rem] leading-none font-semibold lining-nums italic">{numero}</span>
    <span className="mt-1 block text-[0.8rem] leading-tight">{nome}</span>
  </li>
);

function Preferida({ nota }: { nota: NotaDoDiario }) {
  return (
    <div className="flex items-center gap-3">
      <div className="aspect-[3/4] w-14 shrink-0 overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe">
        <Capa url={nota.capa_url} alt="" className="size-full" tamanhoIcone={16} />
      </div>
      <p className="min-w-0 text-sm leading-snug text-cacau">
        A preferida do mês
        <span className="mt-0.5 line-clamp-3 text-[0.95rem] font-medium break-words text-espresso">
          {nota.obra_id === null ? (
            nota.obra_titulo
          ) : (
            <Link to={`/obras/${nota.obra_id}`} className="rounded-sm transition-colors hover:text-rosa-escuro">
              {nota.obra_titulo}
            </Link>
          )}
        </span>
      </p>
    </div>
  );
}
