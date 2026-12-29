import { Link } from "react-router-dom";
import { useApagados } from "../api/consultas";
import { classesBotao } from "./Botao";
import { IconeDesfazer } from "./Icones";

/** Atalho discreto para os apagados, que só aparece quando há o que devolver (de uma obra ou da biblioteca toda). */
export function LinkApagados({ obraId, className = "" }: { obraId?: number; className?: string }) {
  const apagados = useApagados();
  const quantos = (apagados.data ?? []).filter((item) => obraId === undefined || item.obra_id === obraId).length;
  if (quantos === 0) return null;
  return (
    <Link to="/apagados" className={`${classesBotao("fantasma", "sm")} ${className}`}>
      <IconeDesfazer tamanho={16} />
      Ver apagados ({quantos})
    </Link>
  );
}
