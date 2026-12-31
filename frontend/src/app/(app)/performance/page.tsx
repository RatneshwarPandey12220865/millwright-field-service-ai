"use client";

import type { ReactNode } from "react";
import { link, Loading, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { Performance as Data } from "@/lib/types";

const percent = (share: number) => `${Math.round(share * 100)}%`;

function Outcome({
  share,
  children,
}: {
  share: { count: number; of: number };
  children: ReactNode;
}) {
  return (
    <li className="grid items-center gap-x-6 gap-y-2 py-4 sm:grid-cols-[1fr_16rem_6rem]">
      <span className="text-lg">{children}</span>
      {/* One square per case: with so few of them, a percentage would claim too much. */}
      <span aria-hidden className="flex flex-wrap gap-1">
        {Array.from({ length: share.of }, (_, index) => (
          <span
            key={index}
            className={`size-4 ${index < share.count ? "bg-ink" : "border-2 border-band"}`}
          />
        ))}
      </span>
      <strong className="text-lg tabular-nums sm:text-right">
        {share.count} of {share.of}
      </strong>
    </li>
  );
}

const cell = "py-3 pr-6 text-right tabular-nums last:pr-0";

export default function Performance() {
  const { data, error } = useApi<Data>("/performance");
  if (!data) return error ? <Problem>{error.message}</Problem> : <Loading />;
  const { detection, diagnosis } = data.evaluations;
  return (
    <div className="max-w-5xl">
      <h1 className="text-3xl tracking-tight sm:text-4xl">Performance</h1>
      <section className="mt-6">
        <h2 className="text-2xl">In the plants</h2>
        <ul className="mt-2 divide-y divide-line border-y border-line">
          <Outcome share={data.before_limit}>Problems noticed before an alarm limit</Outcome>
          <Outcome share={data.diagnosis_right}>Diagnosis confirmed by the technician</Outcome>
          <Outcome share={data.first_visit}>Repaired on the first visit</Outcome>
          <Outcome share={data.on_time}>Finished on time</Outcome>
        </ul>
        <p className="mt-4 text-lg">
          From the first sign to a confirmed repair it takes{" "}
          <strong>{data.hours_to_repair.toFixed(1)} hours</strong> on average.
        </p>
      </section>

      {detection && (
        <section className="mt-14">
          <h2 className="text-2xl">How early faults are noticed</h2>
          <p className="mt-2 max-w-prose text-soft">
            Measured on {detection.faults} simulated faults and {detection.healthy_days} days
            without a fault. Early means before any alarm limit was reached.
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[38rem]">
              <thead className="border-b-2 border-ink text-left align-bottom">
                <tr>
                  <th className="py-2 pr-6 font-semibold">Method</th>
                  <th className={`${cell} font-semibold`}>Noticed early</th>
                  <th className={`${cell} font-semibold`}>Hours ahead of the limit</th>
                  <th className={`${cell} font-semibold`}>False alarms</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {detection.methods.map((method) => (
                  <tr key={method.key} className={method.key === "load" ? "font-semibold" : ""}>
                    <td className="py-3 pr-6">
                      {method.name}
                      {method.key === "load" && (
                        <span className="block font-normal text-soft">Used in Millwright</span>
                      )}
                    </td>
                    <td className={cell}>{percent(method.early)}</td>
                    <td className={cell}>{method.lead_hours ?? "None"}</td>
                    <td className={cell}>{method.false_alarms}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {diagnosis && (
        <section className="mt-14">
          <h2 className="text-2xl">How often the diagnosis is right</h2>
          <p className="mt-2 max-w-prose text-soft">
            Each fault in the manuals is simulated at three stages. Tested with{" "}
            {diagnosis.model === "offline-rules"
              ? "the built-in rules that run without a language model"
              : diagnosis.model}
            .
          </p>
          <table className="mt-4 w-full max-w-xl">
            <thead className="border-b-2 border-ink text-left">
              <tr>
                <th className="py-2 pr-6 font-semibold">Stage of the fault</th>
                <th className={`${cell} font-semibold`}>Cases</th>
                <th className={`${cell} font-semibold`}>Right</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {diagnosis.stages.map((stage) => (
                <tr key={stage.stage}>
                  <td className="py-3 pr-6">{stage.stage}</td>
                  <td className={cell}>{stage.cases}</td>
                  <td className={cell}>{percent(stage.accuracy)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {diagnosis.misses.length > 0 && (
            <details className="mt-4">
              <summary className={link}>What it got wrong</summary>
              <ul className="mt-2 space-y-1">
                {[...new Set(diagnosis.misses)].map((miss) => (
                  <li key={miss}>{miss.replaceAll(/\w+#/g, "").replaceAll("-", " ")}</li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}
    </div>
  );
}
