interface Props {
  label: string;
  used: number;
  total: number;
  /** Escala comum, para comparar duas barras. */
  scale: number;
}

/** Quanto da memória contratada foi usado no momento mais cheio. */
export function CapacityBar({ label, used, total, scale }: Props) {
  const spare = Math.max(0, total - used);
  const share = (value: number) => `${(value / scale) * 100}%`;
  return (
    <figure className="capacity">
      <figcaption>{label}</figcaption>
      <div className="bar" aria-hidden="true">
        <span className="used" style={{ width: share(used) }} />
        <span className="spare" style={{ width: share(spare) }} />
      </div>
      <p className="bar-legend">
        <span>
          <i className="key used" /> {used.toLocaleString('pt-BR')} GB em uso no pico
        </span>
        <span>
          <i className="key spare" /> {spare.toLocaleString('pt-BR')} GB sobrando
        </span>
      </p>
    </figure>
  );
}
