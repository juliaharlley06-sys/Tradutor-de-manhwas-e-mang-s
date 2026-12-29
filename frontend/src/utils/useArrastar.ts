// Arrastar um cartão da grade para outro lugar com o mouse, só com o que o navegador já tem.
// No toque não arrasta (a grade precisa rolar): ali o caminho é tocar na página e dizer o número.
import { useEffect, useRef, useState, type PointerEvent as PonteiroReact, type RefObject } from "react";

/** Onde o cartão vai cair, e de que lado de qual vizinho a linha aparece. */
export interface Alvo {
  /** 0 = no começo; 1 = depois do primeiro… */
  lugar: number;
  vizinho: number;
  lado: "antes" | "depois";
}

export interface Arraste {
  id: number;
  /** null = o ponteiro saiu da janela: soltar ali não muda nada. */
  alvo: Alvo | null;
}

/** Mexer menos que isso (em pixels) ainda é um clique. */
const FOLGA_DO_CLIQUE = 6;
/** Perto assim da borda, a grade rola sozinha: devagar no começo, até VELOCIDADE (pixels por segundo). */
const BORDA = 90;
const VELOCIDADE = 1500;

/** Os cartões da grade são os elementos com data-cartao={id}, na ordem em que aparecem. */
export function useArrastar(
  /** O elemento que rola, com a grade dentro. */
  rolagem: RefObject<HTMLElement | null>,
  aoSoltar: (id: number, lugar: number) => void,
) {
  const [arraste, setArraste] = useState<Arraste | null>(null);
  /** O cartãozinho que acompanha o ponteiro (precisa estar sempre na tela, escondido quando nada é arrastado). */
  const fantasma = useRef<HTMLDivElement>(null);
  const cancelar = useRef<(() => void) | null>(null);
  const soltarAgora = useRef(aoSoltar);
  useEffect(() => {
    soltarAgora.current = aoSoltar;
  });
  useEffect(() => () => cancelar.current?.(), []);

  function aoPressionar(evento: PonteiroReact, cartao: HTMLElement) {
    const area = rolagem.current;
    if (!area || cancelar.current || evento.button !== 0 || evento.pointerType === "touch") return;

    const id = Number(cartao.dataset.cartao);
    const { pointerId, clientX: x0, clientY: y0 } = evento;
    let x = x0;
    let y = y0;
    let quadro = 0;
    let quadroAnterior = 0;
    let atual: Arraste | null = null;

    function mostrar() {
      const alvo = alvoNoPonto(area!, x, y);
      if (!atual || alvo?.vizinho !== atual.alvo?.vizinho || alvo?.lado !== atual.alvo?.lado) {
        atual = { id, alvo };
        setArraste(atual);
      }
    }

    // Uma vez por quadro: leva o cartãozinho até o ponteiro, rola perto da borda e vê onde cairia.
    function acompanhar(agora: number) {
      if (fantasma.current) fantasma.current.style.transform = `translate(${x}px, ${y}px)`;
      const segundos = Math.min(agora - quadroAnterior, 50) / 1000;
      quadroAnterior = agora;
      if (atual?.alvo) {
        const { top, bottom } = area!.getBoundingClientRect();
        const perto = y < top + BORDA ? y - (top + BORDA) : Math.max(0, y - (bottom - BORDA));
        const forca = Math.min(1, Math.abs(perto) / BORDA) ** 2;
        if (forca) area!.scrollTop += Math.sign(perto) * forca * VELOCIDADE * segundos;
      }
      mostrar();
      quadro = requestAnimationFrame(acompanhar);
    }

    function passar(e: PointerEvent) {
      if (e.pointerId !== pointerId) return;
      if (e.buttons === 0) return parar(); // soltou fora do navegador
      x = e.clientX;
      y = e.clientY;
      if (quadro || Math.hypot(x - x0, y - y0) < FOLGA_DO_CLIQUE) return;
      cartao.setPointerCapture(pointerId);
      quadroAnterior = performance.now();
      acompanhar(quadroAnterior);
    }

    function soltar(e: PointerEvent) {
      if (e.pointerId !== pointerId) return;
      const arrastou = quadro !== 0;
      if (arrastou) {
        engolirClique();
        x = e.clientX;
        y = e.clientY;
        mostrar();
      }
      const alvo = atual?.alvo;
      parar();
      if (arrastou && alvo) soltarAgora.current(id, alvo.lugar);
    }

    // Esc desiste do arraste (e só dele: a janela continua aberta).
    function teclar(e: KeyboardEvent) {
      if (e.key !== "Escape" || !quadro) return;
      e.preventDefault();
      e.stopPropagation();
      window.addEventListener("pointerup", engolirClique, { once: true });
      parar();
    }

    function parar() {
      cancelAnimationFrame(quadro);
      window.removeEventListener("pointermove", passar);
      window.removeEventListener("pointerup", soltar);
      window.removeEventListener("pointercancel", parar);
      window.removeEventListener("keydown", teclar, true);
      cancelar.current = null;
      setArraste(null);
    }

    window.addEventListener("pointermove", passar);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("pointercancel", parar);
    window.addEventListener("keydown", teclar, true);
    cancelar.current = parar;
  }

  return { arraste, fantasma, aoPressionar };
}

/** O vão entre cartões mais perto do ponteiro: na fileira mais próxima, ao lado do cartão mais próximo. */
function alvoNoPonto(area: HTMLElement, x: number, y: number): Alvo | null {
  const janela = (area.closest("dialog") ?? area).getBoundingClientRect();
  if (x < janela.left || x > janela.right || y < janela.top || y > janela.bottom) return null;

  const cartoes = area.querySelectorAll<HTMLElement>("[data-cartao]");
  let perto = { i: -1, dx: Infinity, dy: Infinity, meio: 0 };
  cartoes.forEach((cartao, i) => {
    const { left, right, top, bottom } = cartao.getBoundingClientRect();
    const meio = (left + right) / 2;
    const dx = Math.abs(meio - x);
    const dy = Math.max(top - y, 0, y - bottom);
    if (dy < perto.dy || (dy === perto.dy && dx < perto.dx)) perto = { i, dx, dy, meio };
  });
  if (perto.i < 0) return null;
  const depois = x > perto.meio;
  return {
    lugar: perto.i + (depois ? 1 : 0),
    vizinho: Number(cartoes[perto.i].dataset.cartao),
    lado: depois ? "depois" : "antes",
  };
}

/** O clique que o navegador manda logo depois de soltar não pode escolher a página nem fechar a janela. */
function engolirClique() {
  const engolir = (e: Event) => {
    e.preventDefault();
    e.stopPropagation();
  };
  window.addEventListener("click", engolir, { capture: true, once: true });
  setTimeout(() => window.removeEventListener("click", engolir, true));
}
