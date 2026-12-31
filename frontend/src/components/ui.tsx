"use client";

import { OctagonAlert } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { State } from "@/lib/types";

/** Shape and colour together: a square for an alarm, a triangle for drift, nothing when normal. */
export function Mark({ state, size = 18 }: { state: State; size?: number }) {
  if (state === "ok") return null;
  const limit = state === "limit";
  return (
    <svg
      viewBox="0 0 20 20"
      width={size}
      height={size}
      role="img"
      aria-label={limit ? "Beyond the alarm limit" : "Outside the normal range"}
      className="shrink-0"
    >
      {limit ? (
        <rect x="1" y="1" width="18" height="18" fill="var(--color-alarm)" />
      ) : (
        <path d="M10 1 19.5 18.5H.5z" fill="var(--color-drift)" stroke="var(--color-ink)" />
      )}
      <path
        d={limit ? "M10 4.5v7M10 13.5v2.5" : "M10 7v5.5M10 14.2v2"}
        stroke={limit ? "white" : "var(--color-ink)"}
        strokeWidth="2.4"
      />
    </svg>
  );
}

export function Priority({ value }: { value: number }) {
  const tone =
    value === 1
      ? "bg-alarm text-white"
      : value === 2
        ? "bg-drift text-ink"
        : "border-2 border-band text-soft";
  return (
    <span
      className={`grid size-8 shrink-0 place-items-center text-lg font-bold ${tone}`}
      title={`Priority ${value}`}
    >
      <span className="sr-only">Priority </span>
      {value}
    </span>
  );
}

const BUTTON = {
  primary: "bg-act text-white hover:bg-[#073f61]",
  plain: "border border-band bg-panel hover:border-ink",
};

export function Button({
  tone = "plain",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: keyof typeof BUTTON }) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-sm px-5 text-[1.05rem] font-semibold disabled:opacity-50 ${BUTTON[tone]} ${className}`}
      {...props}
    />
  );
}

export const field =
  "w-full rounded-sm border border-band bg-white px-3 py-2.5 placeholder:text-soft focus:border-act";

export function Field({ name, children }: { name: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{name}</span>
      {children}
    </label>
  );
}

export function Problem({ children }: { children?: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="flex gap-2 rounded-sm bg-alarm-wash px-3 py-2.5 text-[#8d0c21]">
      <OctagonAlert size={19} className="mt-0.5 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

export function Loading() {
  return (
    <p role="status" className="py-16 text-soft">
      Loading
    </p>
  );
}

export const link = "text-act underline underline-offset-3 hover:text-ink";
