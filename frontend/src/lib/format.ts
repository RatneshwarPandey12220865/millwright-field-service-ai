import type { Order, OrderStatus, Sensor, Symptom } from "./types";

export function ago(iso: string, now = Date.now()): string {
  const minutes = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

export const olderThan = (iso: string, seconds: number, now = Date.now()) =>
  now - new Date(iso).getTime() > seconds * 1000;

export function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
}

export function moment(iso: string): string {
  const date = new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  return `${date}, ${clock(iso)}`;
}

function span(minutes: number): string {
  if (minutes < 60) return `${Math.round(minutes)} min`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h`;
  return `${Math.round(minutes / 1440)} days`;
}

/** "Due in 3 h" or "2 h overdue". */
export function due(order: Pick<Order, "due_at" | "status">, now = Date.now()): string {
  const minutes = (new Date(order.due_at).getTime() - now) / 60_000;
  return minutes >= 0 ? `Due in ${span(minutes)}` : `${span(-minutes)} overdue`;
}

export const overdue = (order: Pick<Order, "due_at">, now = Date.now()) =>
  new Date(order.due_at).getTime() < now;

export const reading = (value: number | null, decimals: number) =>
  value === null ? "No data" : value.toFixed(decimals);

export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export const PRIORITY: Record<number, string> = {
  1: "Immediately",
  2: "Today",
  3: "Within three days",
  4: "Within a week",
};

export const STATUS: Record<OrderStatus, string> = {
  planned: "Needs a technician",
  assigned: "Assigned",
  started: "Being repaired",
  checking: "Watching the readings",
  closed: "Closed",
  cancelled: "Cancelled",
};

export const SKILL: Record<string, string> = {
  mechanical: "Mechanical",
  vibration: "Vibration analysis",
  lubrication: "Lubrication",
  "compressed-air": "Compressed air",
  refrigeration: "Refrigeration",
};

/** "4.82 mm/s, normally 1.8 at this load" */
export function compare(symptom: Symptom): string {
  const short = (value: number) => Number(value.toPrecision(3));
  const now = `${short(symptom.value)} ${symptom.unit}`;
  if (symptom.expected === null) return now;
  return `${now}, normally ${short(symptom.expected)} at this load`;
}

export function condition(sensor: Sensor): string {
  if (sensor.state === "limit") return "beyond the alarm limit";
  if (sensor.state === "drift") return "outside its normal range";
  return "normal";
}
