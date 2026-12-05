/**
 * Barra de progresso rosa peônia. Com `fracao` (0 a 1) mostra quanto já foi;
 * sem ela, mostra um brilho indo e voltando (quando não dá para saber quanto falta).
 */
export function BarraProgresso({ fracao, rotulo }: { fracao?: number | null; rotulo: string }) {
  const determinada = typeof fracao === "number";
  const porcento = determinada ? Math.round(Math.min(1, Math.max(0, fracao)) * 100) : undefined;

  return (
    <div
      role="progressbar"
      aria-label={rotulo}
      aria-valuemin={determinada ? 0 : undefined}
      aria-valuemax={determinada ? 100 : undefined}
      aria-valuenow={porcento}
      className="relative h-3 w-full overflow-hidden rounded-full border border-borda bg-white"
    >
      {determinada ? (
        <div
          className="h-full rounded-full bg-peonia-forte transition-[width] duration-200 ease-out"
          style={{ width: `${porcento}%` }}
        />
      ) : (
        <div className="absolute inset-y-0 left-0 w-2/5 rounded-full bg-peonia-forte motion-safe:animate-vaivem motion-reduce:w-full motion-reduce:opacity-60" />
      )}
    </div>
  );
}
