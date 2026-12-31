import { expect, test } from "vitest";
import { due } from "./format";
import { position, scaleOf, ticks } from "./scale";
import type { Sensor } from "./types";

const sensor = (values: Partial<Sensor>): Sensor => ({
  kind: "vibration",
  name: "Vibration",
  unit: "mm/s",
  decimals: 2,
  value: 1.8,
  state: "ok",
  low: null,
  high: 4.5,
  normal_low: 1.4,
  normal_high: 2.2,
  seen_at: null,
  ...values,
});

test("the normal band sits in the middle and the limit stays visible", () => {
  const scale = scaleOf(sensor({ low: 0.5, normal_low: 3, normal_high: 4, value: 3.5, high: 6 }));
  expect(position(3.5, scale)).toBeCloseTo(0.5);
  expect(position(6, scale)).toBeLessThan(1);
  expect(position(0.5, scale)).toBeGreaterThan(0);
});

test("a value far beyond the limit widens the scale instead of leaving it", () => {
  const value = 9;
  expect(position(value, scaleOf(sensor({ value })))).toBeLessThan(1);
});

test("a machine without data still has a scale", () => {
  const empty = { value: null, high: null, normal_low: null, normal_high: null };
  expect(scaleOf(sensor(empty))).toEqual({ min: 0, max: 1 });
});

test("axis values are round and inside the range", () => {
  expect(ticks(1.3, 4.9)).toEqual([2, 4]);
  expect(ticks(44, 83)).toEqual([60, 80]);
  expect(ticks(0, 100)).toEqual([0, 50, 100]);
});

test("due times", () => {
  const now = Date.parse("2026-08-10T12:00:00Z");
  expect(due({ due_at: "2026-08-10T15:00:00Z", status: "planned" }, now)).toBe("Due in 3 h");
  expect(due({ due_at: "2026-08-10T11:30:00Z", status: "planned" }, now)).toBe("30 min overdue");
});
