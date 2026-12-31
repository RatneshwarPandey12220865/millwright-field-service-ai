"use client";

import Link from "next/link";
import { use, useState, type FormEvent } from "react";
import { Symptoms } from "@/components/diagnosis";
import { Indicator } from "@/components/indicator";
import { useMe } from "@/components/shell";
import { Trend } from "@/components/trend";
import { Button, Field, field, link, Loading, Mark, Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import { moment } from "@/lib/format";
import type { Asset, Incident, Point, Section } from "@/lib/types";

const RANGES = [
  [6, "6 hours"],
  [24, "24 hours"],
  [72, "3 days"],
  [336, "2 weeks"],
] as const;

const OUTCOME = { open: "Open", dismissed: "Dismissed", resolved: "Repaired" };

function Simulate({ asset }: { asset: Asset }) {
  const { data: manual } = useApi<Section[]>(`/manuals/${asset.model}`);
  const { data: health } = useApi<{ demo: boolean }>("/health");
  const [kind, setKind] = useState("");
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  if (!health?.demo || !manual) return null;

  async function begin(event: FormEvent) {
    event.preventDefault();
    setProblem("");
    try {
      await api("/demo/faults", "POST", { asset_id: asset.id, kind });
      setNote(
        "The fault develops over the next 90 seconds. It ends when a technician records this cause.",
      );
    } catch (error) {
      setProblem((error as ApiError).message);
    }
  }

  return (
    <section>
      <h2 className="text-xl">Simulate a fault</h2>
      <p className="mt-1 text-soft">
        These machines are simulated. Let one fail and follow it from the first drift to the repair.
      </p>
      <form onSubmit={begin} className="mt-3 flex gap-2">
        <select
          className={field}
          required
          aria-label="Fault"
          value={kind}
          onChange={(event) => setKind(event.target.value)}
        >
          <option value="">Choose a fault</option>
          {manual
            .filter((section) => section.is_fault)
            .map((section) => (
              <option key={section.key} value={section.key}>
                {section.title}
              </option>
            ))}
        </select>
        <Button type="submit">Start</Button>
      </form>
      <div className="mt-3" aria-live="polite">
        {problem ? <Problem>{problem}</Problem> : note}
      </div>
    </section>
  );
}

function Dismiss({ incident, onDone }: { incident: Incident; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState("");
  async function dismiss(event: FormEvent) {
    event.preventDefault();
    try {
      await api(`/incidents/${incident.id}/dismiss`, "POST", { reason });
      onDone();
    } catch (error) {
      setProblem((error as ApiError).message);
    }
  }
  return (
    <details className="mt-5">
      <summary className={link}>This is not a fault</summary>
      <form onSubmit={dismiss} className="mt-3 space-y-3">
        <p className="text-soft">
          Millwright then cancels the work order and stays quiet about these readings until they are
          back to normal.
        </p>
        <Field name="Why are these readings fine?">
          <input
            className={field}
            required
            minLength={3}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
        <Problem>{problem}</Problem>
        <Button type="submit">Dismiss</Button>
      </form>
    </details>
  );
}

export default function Machine({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const me = useMe();
  const [hours, setHours] = useState(24);
  const [hover, setHover] = useState<number | null>(null);
  const { data: asset, error, mutate } = useApi<Asset>(`/assets/${id}`, { refreshInterval: 5000 });
  const { data: history } = useApi<{ kind: string; points: Point[] }[]>(
    `/assets/${id}/history?hours=${hours}`,
    { refreshInterval: 30_000, keepPreviousData: true },
  );
  const { data: incidents, mutate: reload } = useApi<Incident[]>(`/incidents?asset_id=${id}`, {
    refreshInterval: 5000,
  });
  if (!asset) return error ? <Problem>{error.message}</Problem> : <Loading />;

  const open = incidents?.find((incident) => incident.status === "open");
  const past = incidents?.filter((incident) => incident.status !== "open") ?? [];
  const ends = history?.flatMap((s) => s.points.slice(-1).map((p) => Date.parse(p.at))) ?? [];
  const to = Math.max(0, ...ends);
  const from = to - hours * 3_600_000;

  return (
    <>
      <p>
        <Link href="/" className={link}>
          {asset.site}
        </Link>
      </p>
      <h1 className="mt-1 flex items-center gap-3 text-3xl tracking-tight sm:text-4xl">
        <Mark state={asset.state} size={28} />
        {asset.name}
      </h1>
      <p className="mt-1 text-lg text-soft">
        {asset.id},{" "}
        <Link href={`/manuals/${asset.model}`} className={link}>
          {asset.model_name}
        </Link>
      </p>
      {!asset.online && (
        <p className="mt-4 max-w-prose font-semibold">
          This machine sends no readings. The values below are the last ones it sent.
        </p>
      )}
      <div className="mt-6 flex flex-wrap gap-x-4 gap-y-5 border-y border-line bg-panel px-3 py-5 sm:gap-x-8 sm:px-6">
        {asset.sensors.map((sensor) => (
          <Indicator key={sensor.kind} sensor={sensor} />
        ))}
      </div>

      <div className="mt-8 grid gap-x-14 gap-y-10 lg:grid-cols-[1fr_22rem]">
        <section className="min-w-0">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl">Readings</h2>
            <div className="flex border border-band" role="group" aria-label="Period">
              {RANGES.map(([value, name]) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={hours === value}
                  onClick={() => setHours(value)}
                  className="min-h-10 px-3 aria-pressed:bg-ink aria-pressed:text-white sm:px-4"
                >
                  {name}
                </button>
              ))}
            </div>
          </div>
          <p className="mb-4 flex flex-wrap gap-x-6 text-soft">
            <span className="flex items-center gap-2">
              <span aria-hidden className="h-0.5 w-5 bg-ink" />
              Measured
            </span>
            <span className="flex items-center gap-2">
              <span aria-hidden className="h-3.5 w-5 bg-band/45" />
              Expected at the load of that moment
            </span>
          </p>
          {history ? (
            <div className="space-y-4">
              {asset.sensors.map((sensor) => (
                <Trend
                  key={sensor.kind}
                  sensor={sensor}
                  points={history.find((series) => series.kind === sensor.kind)?.points ?? []}
                  from={from}
                  to={to}
                  hover={hover}
                  onHover={setHover}
                />
              ))}
            </div>
          ) : (
            <Loading />
          )}
        </section>

        <aside className="space-y-10 max-lg:order-first">
          <section>
            <h2 className="text-xl">{open ? "What is wrong" : "Nothing is wrong"}</h2>
            {open ? (
              <div className="mt-3">
                <Symptoms incident={open} />
                <p className="mt-5">
                  {open.work_order_id ? (
                    <Link
                      href={`/work/${open.work_order_id}`}
                      className="flex min-h-11 items-center justify-center rounded-sm bg-act px-5 text-center text-[1.05rem] font-semibold text-white hover:bg-[#073f61]"
                    >
                      Open the work order
                    </Link>
                  ) : (
                    (open.error ?? "Looking for the cause in the manual")
                  )}
                </p>
                {me.role === "planner" && !open.limit_breached && (
                  <Dismiss
                    incident={open}
                    onDone={() => {
                      void reload();
                      void mutate();
                    }}
                  />
                )}
              </div>
            ) : (
              <p className="mt-1 text-soft">All readings are what this machine normally shows.</p>
            )}
          </section>
          {me.role === "planner" && !open && <Simulate key={asset.id} asset={asset} />}
          <section>
            <h2 className="text-xl">Earlier incidents</h2>
            {past.length === 0 && <p className="mt-1 text-soft">None so far</p>}
            <ul className="mt-2 divide-y divide-line">
              {past.map((incident) => (
                <li key={incident.id} className="py-3">
                  <p className="font-semibold">
                    {incident.symptoms.map((s) => `${s.name} ${s.direction}`).join(", ")}
                  </p>
                  <p className="text-soft">
                    {moment(incident.opened_at)}. {OUTCOME[incident.status]}
                    {incident.dismiss_reason && `: ${incident.dismiss_reason}`}
                  </p>
                  {incident.work_order_id && (
                    <Link href={`/work/${incident.work_order_id}`} className={link}>
                      Work order {incident.work_order_id}
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
    </>
  );
}
