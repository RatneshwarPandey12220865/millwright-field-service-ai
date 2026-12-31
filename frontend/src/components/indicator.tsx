import { condition, reading } from "@/lib/format";
import { position, scaleOf } from "@/lib/scale";
import type { Sensor } from "@/lib/types";

const HEIGHT = 112;
const COLOUR = { ok: "var(--color-ink)", drift: "var(--color-drift)", limit: "var(--color-alarm)" };

/**
 * A moving pointer on a vertical scale. The dark band is what this machine normally shows at its
 * current load, and the ends beyond the alarm limits are cut off by a line. A row of these can be
 * read at a glance: all pointers on their bands means all is well.
 */
export function Indicator({ sensor }: { sensor: Sensor }) {
  const scale = scaleOf(sensor);
  const y = (value: number) => HEIGHT * (1 - position(value, scale));
  const isLoad = sensor.kind === "load";
  const known = sensor.normal_low !== null && sensor.normal_high !== null;
  return (
    <figure className="flex w-[4.55rem] flex-col items-center text-center">
      <svg
        viewBox={`-20 -4 48 ${HEIGHT + 8}`}
        className="h-32 w-14"
        role="img"
        aria-label={`${sensor.name} ${reading(sensor.value, sensor.decimals)} ${sensor.unit}, ${condition(sensor)}`}
      >
        <rect x="-9" width="16" height={HEIGHT} fill="var(--color-track)" />
        {isLoad && sensor.value !== null && (
          <rect
            x="-9"
            width="16"
            y={y(sensor.value)}
            height={HEIGHT - y(sensor.value)}
            fill="var(--color-band)"
          />
        )}
        {known && (
          <rect
            x="-9"
            width="16"
            y={y(sensor.normal_high!)}
            height={Math.max(4, y(sensor.normal_low!) - y(sensor.normal_high!))}
            fill="var(--color-band)"
          />
        )}
        {[sensor.low, sensor.high].map(
          (limit) =>
            limit !== null && (
              <line
                key={limit}
                x1="-12"
                x2="10"
                y1={y(limit)}
                y2={y(limit)}
                stroke="var(--color-ink)"
                strokeWidth="1.5"
              />
            ),
        )}
        {sensor.value !== null && !isLoad && (
          <g className="pointer" style={{ transform: `translateY(${y(sensor.value)}px)` }}>
            <line x1="-9" x2="8" stroke={COLOUR[sensor.state]} strokeWidth="3" />
            <path
              d="M7 0 20 -7V7z"
              fill={COLOUR[sensor.state]}
              stroke="var(--color-ink)"
              strokeWidth={sensor.state === "drift" ? 1 : 0}
            />
          </g>
        )}
      </svg>
      <figcaption className="leading-tight">
        <span
          className={`block text-lg font-semibold tabular-nums ${sensor.state === "limit" ? "text-alarm" : ""}`}
        >
          {reading(sensor.value, sensor.decimals)}
        </span>
        <span className="block text-sm text-soft">{sensor.unit}</span>
        <span className="mt-0.5 block text-[0.83rem]">{sensor.name}</span>
      </figcaption>
    </figure>
  );
}
