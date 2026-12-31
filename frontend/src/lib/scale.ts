import type { Sensor } from "./types";

export interface Scale {
  min: number;
  max: number;
}

/**
 * The range an indicator shows. It holds the normal band, every alarm limit and the current value,
 * with some room, so that the band sits at a similar height on every indicator.
 */
export function scaleOf(sensor: Sensor): Scale {
  if (sensor.kind === "load") return { min: 0, max: 100 };
  const marks = [sensor.normal_low, sensor.normal_high, sensor.low, sensor.high, sensor.value];
  const known = marks.filter((mark): mark is number => mark !== null);
  if (!known.length) return { min: 0, max: 1 };
  let [min, max] = [Math.min(...known), Math.max(...known)];
  const middle = ((sensor.normal_low ?? min) + (sensor.normal_high ?? max)) / 2;
  // Keep the normal band in the middle when there is a limit on one side only.
  const reach = Math.max(max - middle, middle - min) || 1;
  [min, max] = [middle - reach, middle + reach];
  const room = (max - min) * 0.08;
  return { min: Math.max(0, min - room), max: max + room };
}

/** Position on the scale from 0 at the bottom to 1 at the top. */
export function position(value: number, { min, max }: Scale): number {
  return Math.min(1, Math.max(0, (value - min) / (max - min)));
}

/** Round axis values that cover the range, three to five of them. */
export function ticks(min: number, max: number): number[] {
  const span = max - min || 1;
  const rough = span / 3;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((size) => size >= rough) ?? 10 * power;
  const first = Math.ceil(min / step);
  const result: number[] = [];
  for (let index = first; index * step <= max; index += 1) {
    result.push(Number((index * step).toPrecision(12)));
  }
  return result;
}
