import { useId, useMemo, useState } from "react";

export interface ChartSeries {
  label: string;
  color: string;
  values: (number | null)[];
  dashed?: boolean;
}

function niceMax(value: number): number {
  if (!Number.isFinite(value) || value <= 0) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const normalized = value / magnitude;
  const step = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
  return step * magnitude;
}

function nearestIndex(times: number[], value: number): number {
  if (!times.length) return 0;
  let low = 0;
  let high = times.length - 1;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (times[middle] <= value) low = middle;
    else high = middle - 1;
  }
  return low;
}

export function LineChart({
  times,
  series,
  unit,
  height = 210,
  cursor,
  onSeek,
  labelForTime,
  area = false,
}: {
  times: number[];
  series: ChartSeries[];
  unit?: string;
  height?: number;
  cursor?: number;
  onSeek?: (minute: number) => void;
  labelForTime?: (minute: number) => string;
  area?: boolean;
}) {
  const width = 760;
  const padding = { left: 48, right: 16, top: 14, bottom: 26 };
  const gradientId = useId();
  const [hover, setHover] = useState<number | null>(null);
  const maxValue = useMemo(() => {
    let observed = 0;
    for (const row of series) {
      for (const value of row.values) {
        if (value !== null && Number.isFinite(value)) observed = Math.max(observed, value);
      }
    }
    return niceMax(observed * 1.08);
  }, [series]);
  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;
  const maxTime = times[times.length - 1] || 1;
  const x = (minute: number) => padding.left + (minute / maxTime) * plotWidth;
  const y = (value: number) => padding.top + plotHeight - (value / maxValue) * plotHeight;

  const pathFor = (values: (number | null)[]) => {
    let path = "";
    let open = false;
    values.forEach((value, index) => {
      if (value === null || !Number.isFinite(value)) {
        open = false;
        return;
      }
      const px = x(times[index]);
      const py = y(value);
      path += `${open ? "L" : "M"}${px.toFixed(1)},${py.toFixed(1)}`;
      open = true;
    });
    return path;
  };

  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const activeMinute = hover ?? cursor;
  const activeIndex =
    activeMinute === undefined ? null : nearestIndex(times, activeMinute);
  const activeTime = activeIndex === null ? null : times[activeIndex];

  return (
    <div className="chart">
      <div className="chart-legend">
        {series.map((row) => (
          <span key={row.label}>
            <i style={{ background: row.color }} />
            {row.label}
          </span>
        ))}
        {unit ? <em>{unit}</em> : null}
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={series.map((row) => row.label).join(", ")}
        onMouseLeave={() => setHover(null)}
        onClick={(event) => {
          if (!onSeek) return;
          const rect = event.currentTarget.getBoundingClientRect();
          const fraction = (event.clientX - rect.left) / rect.width;
          const px = fraction * width;
          const minute =
            ((px - padding.left) / plotWidth) * maxTime;
          onSeek(Math.max(0, Math.min(maxTime, minute)));
        }}
      >
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={series[0]?.color ?? "#38bdf8"} stopOpacity="0.25" />
            <stop offset="100%" stopColor={series[0]?.color ?? "#38bdf8"} stopOpacity="0" />
          </linearGradient>
        </defs>
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={padding.left}
              x2={width - padding.right}
              y1={padding.top + plotHeight * tick}
              y2={padding.top + plotHeight * tick}
              className="chart-grid"
            />
            <text
              x={padding.left - 8}
              y={padding.top + plotHeight * tick + 4}
              textAnchor="end"
              className="chart-axis"
            >
              {Math.round(maxValue * (1 - tick)).toLocaleString("en-IN")}
            </text>
          </g>
        ))}
        {ticks.map((tick) => (
          <text
            key={`x-${tick}`}
            x={padding.left + plotWidth * tick}
            y={height - 6}
            textAnchor={tick === 0 ? "start" : tick === 1 ? "end" : "middle"}
            className="chart-axis"
          >
            {labelForTime
              ? labelForTime(maxTime * tick)
              : `${Math.round(maxTime * tick)}m`}
          </text>
        ))}
        {area && series[0] ? (
          <path
            d={`${pathFor(series[0].values)}L${x(maxTime)},${y(0)}L${x(0)},${y(0)}Z`}
            fill={`url(#${gradientId})`}
            stroke="none"
          />
        ) : null}
        {series.map((row) => (
          <path
            key={row.label}
            d={pathFor(row.values)}
            fill="none"
            stroke={row.color}
            strokeWidth={1.8}
            strokeDasharray={row.dashed ? "5 4" : undefined}
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        ))}
        {activeTime !== null && activeIndex !== null ? (
          <g>
            <line
              x1={x(activeTime)}
              x2={x(activeTime)}
              y1={padding.top}
              y2={padding.top + plotHeight}
              className="chart-cursor"
            />
            {series.map((row) => {
              const value = row.values[activeIndex];
              if (value === null || !Number.isFinite(value)) return null;
              return (
                <circle
                  key={row.label}
                  cx={x(activeTime)}
                  cy={y(value)}
                  r={3.4}
                  fill={row.color}
                  stroke="#08111b"
                  strokeWidth={1.4}
                />
              );
            })}
          </g>
        ) : null}
        <rect
          x={padding.left}
          y={padding.top}
          width={plotWidth}
          height={plotHeight}
          fill="transparent"
          onMouseMove={(event) => {
            const rect = event.currentTarget.getBoundingClientRect();
            const fraction = (event.clientX - rect.left) / rect.width;
            setHover((fraction * maxTime) as number);
          }}
        />
      </svg>
      {activeTime !== null ? (
        <div className="chart-readout">
          <span>{labelForTime ? labelForTime(activeTime) : `${activeTime.toFixed(0)} min`}</span>
          {series.map((row) => {
            const value = row.values[activeIndex ?? 0];
            return (
              <span key={row.label}>
                <i style={{ background: row.color }} />
                {row.label}: {value === null ? "—" : Math.round(value * 10) / 10}
              </span>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

export function Sparkline({
  values,
  color = "#38bdf8",
  height = 34,
  width = 120,
}: {
  values: (number | null)[];
  color?: string;
  height?: number;
  width?: number;
}) {
  const points = values
    .map((value, index) => ({ value, index }))
    .filter((row) => row.value !== null) as { value: number; index: number }[];
  if (!points.length) return <span className="sparkline-empty">—</span>;
  const max = Math.max(...points.map((row) => row.value), 1);
  const min = Math.min(...points.map((row) => row.value), 0);
  const span = max - min || 1;
  const path = points
    .map((row, index) => {
      const x = (row.index / Math.max(1, values.length - 1)) * width;
      const y = height - ((row.value - min) / span) * (height - 4) - 2;
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join("");
  return (
    <svg className="sparkline" viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <path d={path} fill="none" stroke={color} strokeWidth="1.6" />
    </svg>
  );
}

export function ComparisonBars({
  rows,
  unit,
  higherIsBetter = false,
}: {
  rows: { label: string; value: number; color?: string; detail?: string }[];
  unit?: string;
  higherIsBetter?: boolean;
}) {
  const max = Math.max(...rows.map((row) => Math.abs(row.value)), 1);
  const best = higherIsBetter
    ? Math.max(...rows.map((row) => row.value))
    : Math.min(...rows.map((row) => row.value));
  return (
    <div className="comparison-bars">
      {rows.map((row) => (
        <div
          key={row.label}
          className={`comparison-row ${row.value === best ? "is-best" : ""}`}
        >
          <span>{row.label}</span>
          <div className="comparison-track">
            <div
              className="comparison-fill"
              style={{
                width: `${Math.max(2, (Math.abs(row.value) / max) * 100)}%`,
                background: row.color ?? "#38bdf8",
              }}
            />
          </div>
          <strong className="mono">
            {row.value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}
            {unit ? <small>{unit}</small> : null}
          </strong>
          {row.detail ? <em>{row.detail}</em> : null}
        </div>
      ))}
    </div>
  );
}
