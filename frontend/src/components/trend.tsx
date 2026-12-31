"use client";

import { useEffect, useRef, useState } from "react";
import { clock, moment, reading } from "@/lib/format";
import { ticks } from "@/lib/scale";
import type { Point, Sensor } from "@/lib/types";

const HEIGHT = 132;
const LEFT = 46;
const RIGHT = 14;
const TOP = 10;
const BOTTOM = 22;

/** Splits where readings are missing, so that a gap is not drawn as a line. */
function pieces(points: Point[], step: number): Point[][] {
  const result: Point[][] = [];
  points.forEach((point, index) => {
    const previous = points[index - 1];
    const gap = previous && Date.parse(point.at) - Date.parse(previous.at) > step * 2.5;
    if (!previous || gap) result.push([]);
    result.at(-1)!.push(point);
  });
  return result;
}

export function Trend({
  sensor,
  points,
  from,
  to,
  hover,
  onHover,
}: {
  sensor: Sensor;
  points: Point[];
  from: number;
  to: number;
  hover: number | null; // moment under the pointer, shared by all charts of the machine
  onHover: (at: number | null) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  useEffect(() => {
    const watcher = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    watcher.observe(box.current!);
    return () => watcher.disconnect();
  }, []);

  const values = points.flatMap((p) => [
    p.low,
    p.high,
    p.expected_low ?? p.low,
    p.expected_high ?? p.high,
  ]);
  const latest = points.at(-1)?.value;
  // Show an alarm limit once the readings come near it. Always showing it would flatten the line.
  const near = (limit: number | null): limit is number => {
    if (limit === null || !values.length) return false;
    const [low, high] = [Math.min(...values), Math.max(...values)];
    const reach = (high - low) * 0.9;
    return limit <= high + reach && limit >= low - reach;
  };
  const limits = [sensor.low, sensor.high].filter(near);
  let [min, max] = [Math.min(...values, ...limits), Math.max(...values, ...limits)];
  const room = (max - min || 1) * 0.08;
  [min, max] = sensor.kind === "load" ? [0, 100] : [min - room, max + room];

  const x = (at: number) => LEFT + ((at - from) / (to - from)) * (width - LEFT - RIGHT);
  const y = (value: number) => TOP + (1 - (value - min) / (max - min)) * (HEIGHT - TOP - BOTTOM);
  const at = (point: Point) => x(Date.parse(point.at));
  const step = points.length > 1 ? Date.parse(points[1]!.at) - Date.parse(points[0]!.at) : 1;
  const parts = pieces(points, step);
  const line = parts.map((p) => "M" + p.map((q) => `${at(q)},${y(q.value)}`).join("L")).join("");
  const band = parts
    .map((part) => part.filter((p) => p.expected_low !== null))
    .filter((part) => part.length > 1)
    .map((part) => {
      const upper = part.map((p) => `${at(p)},${y(p.expected_high!)}`).join("L");
      const lower = part.toReversed().map((p) => `${at(p)},${y(p.expected_low!)}`);
      return `M${upper}L${lower.join("L")}Z`;
    })
    .join("");

  const near_ = hover === null ? undefined : nearest(points, hover, step);
  const hours = (to - from) / 3_600_000;
  const marks = [0, 0.25, 0.5, 0.75, 1].map((share) => from + share * (to - from));
  const colour = {
    ok: "var(--color-ink)",
    drift: "var(--color-drift)",
    limit: "var(--color-alarm)",
  };

  return (
    <figure className="border-t border-line pt-3">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4">
        <span className="font-semibold">{sensor.name}</span>
        <span className="text-soft tabular-nums">
          {near_ ? (
            <>
              {moment(near_.at)}:{" "}
              <strong className="text-ink">
                {reading(near_.value, sensor.decimals)} {sensor.unit}
              </strong>
              {near_.expected_low !== null &&
                `, expected ${reading(near_.expected_low, sensor.decimals)} to ${reading(near_.expected_high, sensor.decimals)}`}
            </>
          ) : (
            <strong className="text-ink">
              {reading(sensor.value ?? latest ?? null, sensor.decimals)} {sensor.unit}
            </strong>
          )}
        </span>
      </figcaption>
      <div ref={box}>
        {points.length > 0 ? (
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-label={`${sensor.name} over the last ${hours} hours`}
            onPointerMove={(event) => {
              const left = event.currentTarget.getBoundingClientRect().left;
              const share = (event.clientX - left - LEFT) / (width - LEFT - RIGHT);
              onHover(from + Math.min(1, Math.max(0, share)) * (to - from));
            }}
            onPointerLeave={() => onHover(null)}
            className="block touch-pan-y"
          >
            {ticks(min, max).map((tick) => (
              <g key={tick}>
                <line
                  x1={LEFT}
                  x2={width - RIGHT}
                  y1={y(tick)}
                  y2={y(tick)}
                  stroke="var(--color-track)"
                />
                <text
                  x={LEFT - 8}
                  y={y(tick) + 4.5}
                  textAnchor="end"
                  className="fill-soft text-[13px] tabular-nums"
                >
                  {tick}
                </text>
              </g>
            ))}
            <path d={band} fill="var(--color-band)" opacity="0.45" />
            {limits.map((limit) => (
              <g key={limit}>
                <line
                  x1={LEFT}
                  x2={width - RIGHT}
                  y1={y(limit)}
                  y2={y(limit)}
                  stroke="var(--color-soft)"
                  strokeWidth="1.5"
                  strokeDasharray="7 4"
                />
                <text x={LEFT + 6} y={y(limit) - 5} className="fill-ink text-[13px]">
                  Alarm limit {limit}
                </text>
              </g>
            ))}
            <path
              d={line}
              fill="none"
              stroke="var(--color-ink)"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            {near_ && (
              <>
                <line
                  x1={at(near_)}
                  x2={at(near_)}
                  y1={TOP}
                  y2={HEIGHT - BOTTOM}
                  stroke="var(--color-soft)"
                />
                <circle
                  cx={at(near_)}
                  cy={y(near_.value)}
                  r="5"
                  fill="var(--color-ink)"
                  stroke="var(--color-room)"
                  strokeWidth="2"
                />
              </>
            )}
            {latest !== undefined && !near_ && (
              <circle
                cx={at(points.at(-1)!)}
                cy={y(latest)}
                r="5.5"
                fill={colour[sensor.state]}
                stroke="var(--color-ink)"
                strokeWidth={sensor.state === "drift" ? 1.5 : 0}
              />
            )}
            {marks.map((mark, index) => (
              <text
                key={mark}
                x={x(mark)}
                y={HEIGHT - 5}
                textAnchor={index === 0 ? "start" : index === 4 ? "end" : "middle"}
                className="fill-soft text-[13px] tabular-nums"
              >
                {hours > 24
                  ? new Date(mark).toLocaleDateString("en-GB", { day: "numeric", month: "short" })
                  : clock(new Date(mark).toISOString())}
              </text>
            ))}
          </svg>
        ) : (
          <p className="py-6 text-soft">No readings in this period</p>
        )}
      </div>
    </figure>
  );
}

function nearest(points: Point[], at: number, step: number): Point | undefined {
  let best: Point | undefined;
  for (const point of points) {
    if (!best || Math.abs(Date.parse(point.at) - at) < Math.abs(Date.parse(best.at) - at))
      best = point;
  }
  return best && Math.abs(Date.parse(best.at) - at) <= step * 2 ? best : undefined;
}
