import type { BookChart } from "../types";

const PALETTE = [
  "#7c3f1d",
  "#2563eb",
  "#059669",
  "#d97706",
  "#7c3aed",
  "#0d9488",
  "#e11d48",
  "#475569",
];

function colorAt(idx: number, override?: string): string {
  return override || PALETTE[idx % PALETTE.length];
}

export function ChartRenderer({ chart }: { chart?: BookChart }) {
  if (!chart || !chart.data || chart.data.length === 0) return null;

  const maxVal = Math.max(...chart.data.map((d) => Math.max(0, d.value)), 1);
  const totalVal = chart.data.reduce((s, d) => s + Math.max(0, d.value), 0) || 1;
  const unit = chart.unit ? ` ${chart.unit}` : "";

  return (
    <div className="card-alt" style={{ marginTop: 18 }}>
      <div className="mono" style={{ fontSize: "0.72rem", color: "var(--muted)", marginBottom: 4 }}>
        DATA CHART · {chart.type.replace("_", " ").toUpperCase()}
      </div>
      <div style={{ fontWeight: 700, fontSize: "0.98rem", marginBottom: chart.caption ? 4 : 10 }}>
        {chart.title}
      </div>
      {chart.caption && (
        <div style={{ fontSize: "0.84rem", color: "var(--muted)", marginBottom: 12 }}>
          {chart.caption}
        </div>
      )}

      {(chart.type === "horizontal_bar" || chart.type === "stacked_bar") && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {chart.type === "stacked_bar" && (
            <div
              style={{
                display: "flex",
                height: 22,
                borderRadius: 6,
                overflow: "hidden",
                border: "1px solid var(--border)",
              }}
            >
              {chart.data.map((d, i) => (
                <div
                  key={i}
                  title={`${d.label}: ${d.value}${unit}`}
                  style={{
                    width: `${(Math.max(0, d.value) / totalVal) * 100}%`,
                    background: colorAt(i, d.color),
                  }}
                />
              ))}
            </div>
          )}
          {chart.data.map((d, i) => {
            const pct = Math.round((Math.max(0, d.value) / maxVal) * 100);
            const sharePct = Math.round((Math.max(0, d.value) / totalVal) * 100);
            const col = colorAt(i, d.color);
            return (
              <div key={i}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    fontSize: "0.82rem",
                    marginBottom: 4,
                  }}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 600 }}>
                    <span
                      style={{
                        width: 10,
                        height: 10,
                        borderRadius: 2,
                        background: col,
                        display: "inline-block",
                      }}
                    />
                    {d.label}
                  </span>
                  <span className="mono" style={{ color: "var(--muted)" }}>
                    {d.value.toLocaleString()}
                    {unit} {chart.type === "stacked_bar" ? `(${sharePct}%)` : ""}
                  </span>
                </div>
                {chart.type === "horizontal_bar" && (
                  <div
                    style={{
                      width: "100%",
                      height: 10,
                      borderRadius: 5,
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        width: `${pct}%`,
                        height: "100%",
                        background: col,
                        borderRadius: 4,
                      }}
                    />
                  </div>
                )}
                {d.note && (
                  <div style={{ fontSize: "0.76rem", color: "var(--muted)", marginTop: 2 }}>{d.note}</div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {chart.type === "bar" && (
        <div style={{ overflowX: "auto" }}>
          <svg
            viewBox={`0 0 ${Math.max(360, chart.data.length * 76)} 200`}
            style={{ width: "100%", maxHeight: 220, display: "block" }}
            role="img"
            aria-label={chart.title}
          >
            {chart.data.map((d, i) => {
              const barW = 42;
              const gap = 30;
              const x = 24 + i * (barW + gap);
              const h = Math.max(4, Math.round((Math.max(0, d.value) / maxVal) * 130));
              const y = 152 - h;
              const col = colorAt(i, d.color);
              return (
                <g key={i}>
                  <rect x={x} y={y} width={barW} height={h} rx={5} fill={col} />
                  <text
                    x={x + barW / 2}
                    y={y - 6}
                    textAnchor="middle"
                    fill="var(--text)"
                    fontSize="11"
                    fontFamily="ui-monospace, monospace"
                  >
                    {d.value}
                    {unit}
                  </text>
                  <text
                    x={x + barW / 2}
                    y={172}
                    textAnchor="middle"
                    fill="var(--muted)"
                    fontSize="11"
                  >
                    {d.label.length > 10 ? `${d.label.slice(0, 9)}…` : d.label}
                  </text>
                </g>
              );
            })}
            <line x1="12" y1="152" x2={Math.max(348, chart.data.length * 76 - 12)} y2="152" stroke="var(--border)" strokeWidth="1" />
          </svg>
        </div>
      )}

      {chart.type === "line" && (
        <div style={{ overflowX: "auto" }}>
          {(() => {
            const width = Math.max(360, chart.data.length * 72);
            const padX = 32;
            const stepX = chart.data.length > 1 ? (width - padX * 2) / (chart.data.length - 1) : 0;
            const pts = chart.data.map((d, i) => ({
              x: padX + i * stepX,
              y: 148 - (Math.max(0, d.value) / maxVal) * 120,
              d,
            }));
            const poly = pts.map((p) => `${p.x},${p.y}`).join(" ");
            return (
              <svg
                viewBox={`0 0 ${width} 195`}
                style={{ width: "100%", maxHeight: 215, display: "block" }}
                role="img"
                aria-label={chart.title}
              >
                <line x1={padX} y1={148} x2={width - padX} y2={148} stroke="var(--border)" strokeWidth="1" />
                <polyline fill="none" stroke="var(--accent)" strokeWidth="2.5" points={poly} />
                {pts.map((p, i) => (
                  <g key={i}>
                    <circle cx={p.x} cy={p.y} r={4.5} fill={colorAt(i, p.d.color)} />
                    <text
                      x={p.x}
                      y={p.y - 10}
                      textAnchor="middle"
                      fill="var(--text)"
                      fontSize="11"
                      fontFamily="ui-monospace, monospace"
                    >
                      {p.d.value}
                      {unit}
                    </text>
                    <text x={p.x} y={169} textAnchor="middle" fill="var(--muted)" fontSize="11">
                      {p.d.label.length > 10 ? `${p.d.label.slice(0, 9)}…` : p.d.label}
                    </text>
                  </g>
                ))}
              </svg>
            );
          })()}
        </div>
      )}

      {chart.type === "donut" && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 18, alignItems: "center" }}>
          <svg viewBox="0 0 140 140" width={136} height={136} role="img" aria-label={chart.title}>
            {(() => {
              const r = 50;
              const c = 2 * Math.PI * r;
              let offset = 0;
              return chart.data.map((d, i) => {
                const frac = Math.max(0, d.value) / totalVal;
                const dash = frac * c;
                const el = (
                  <circle
                    key={i}
                    cx={70}
                    cy={70}
                    r={r}
                    fill="none"
                    stroke={colorAt(i, d.color)}
                    strokeWidth={22}
                    strokeDasharray={`${dash} ${c - dash}`}
                    strokeDashoffset={-offset}
                    transform="rotate(-90 70 70)"
                  />
                );
                offset += dash;
                return el;
              });
            })()}
          </svg>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: "1 1 180px" }}>
            {chart.data.map((d, i) => {
              const pct = Math.round((Math.max(0, d.value) / totalVal) * 100);
              return (
                <div key={i} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: "0.84rem" }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <span
                      style={{
                        width: 10,
                        height: 10,
                        borderRadius: 2,
                        background: colorAt(i, d.color),
                        display: "inline-block",
                      }}
                    />
                    {d.label}
                  </span>
                  <span className="mono" style={{ color: "var(--muted)" }}>
                    {d.value}
                    {unit} ({pct}%)
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
