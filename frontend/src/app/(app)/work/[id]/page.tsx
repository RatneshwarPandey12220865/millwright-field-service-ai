"use client";

import Link from "next/link";
import { use, useState, type FormEvent, type ReactNode } from "react";
import { faultName, Reasons, Source, Symptoms } from "@/components/diagnosis";
import { useMe } from "@/components/shell";
import { Button, Field, field, link, Loading, Mark, Priority, Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import { count, due, moment, overdue, PRIORITY, SKILL, STATUS } from "@/lib/format";
import type { Candidate, OrderDetail, Section } from "@/lib/types";

type Act = (path: string, body?: unknown, method?: string) => Promise<void>;

const skillNames = (skills: string[]) => skills.map((skill) => SKILL[skill] ?? skill).join(", ");

/** Several short facts in a sentence, so that the planner sees why someone is suggested. */
function why(candidate: Candidate): string {
  const travel = candidate.travel_minutes;
  const hours = travel < 60 ? `${travel} min` : `${Math.round(travel / 60)} h`;
  return [
    travel === 0 ? "On site" : `${hours} away`,
    candidate.open_hours ? `${candidate.open_hours} h of other work` : "no other work",
    candidate.on_shift ? "" : "off shift now",
    candidate.visits ? `repaired this machine ${count(candidate.visits, "time")}` : "",
  ]
    .filter(Boolean)
    .join(", ");
}

function Assign({ order, act }: { order: OrderDetail; act: Act }) {
  const { data: people } = useApi<Candidate[]>(`/work-orders/${order.id}/candidates`);
  if (!people) return <Loading />;
  const able = people.filter((person) => person.missing_skills.length === 0);
  const others = people.filter((person) => person.missing_skills.length > 0);
  return (
    <div>
      <ul className="mt-3 divide-y divide-line border-y border-line">
        {able.map((person, index) => {
          const current = person.id === order.technician_id;
          return (
            <li key={person.id} className="flex items-center justify-between gap-4 py-3">
              <div>
                <p className="font-semibold">{person.name}</p>
                <p className="text-soft">{why(person)}</p>
              </div>
              {current ? (
                <span className="font-semibold">Assigned</span>
              ) : (
                <Button
                  tone={index === 0 && !order.technician_id ? "primary" : "plain"}
                  onClick={() => act("/assign", { technician_id: person.id })}
                  aria-label={`Assign ${person.name}`}
                >
                  Assign
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      {able.length === 0 && <p className="mt-3">Nobody has every skill this job needs.</p>}
      {others.length > 0 && (
        <p className="mt-3 text-soft">
          Not trained for this: {others.map((person) => person.name).join(", ")}
        </p>
      )}
    </div>
  );
}

function Steps({ order, act, active }: { order: OrderDetail; act: Act; active: boolean }) {
  return (
    <ol className="mt-3 divide-y divide-line border-y border-line">
      {order.steps.map((step, index) => (
        <li key={index}>
          <label
            className={`flex min-h-12 items-start gap-3.5 py-3 ${active ? "cursor-pointer" : ""}`}
          >
            <input
              type="checkbox"
              checked={step.done}
              disabled={!active}
              onChange={(event) => act(`/steps/${index}`, { done: event.target.checked }, "PUT")}
              className="mt-0.5 size-6 shrink-0 accent-act"
            />
            <span className={`max-w-prose ${step.done ? "text-soft" : ""}`}>
              <span className="tabular-nums">{index + 1}.</span> {step.text}
            </span>
          </label>
        </li>
      ))}
    </ol>
  );
}

function Finish({ order, act }: { order: OrderDetail; act: Act }) {
  const { data: manual } = useApi<Section[]>(`/manuals/${order.model}`);
  const [found, setFound] = useState("");
  const [report, setReport] = useState("");
  function finish(event: FormEvent) {
    event.preventDefault();
    void act("/finish", { found, report });
  }
  return (
    <form onSubmit={finish} className="mt-3 max-w-xl space-y-4">
      <Field name="What was the cause?">
        <select
          className={field}
          required
          value={found}
          onChange={(event) => setFound(event.target.value)}
        >
          <option value="">Choose what you found</option>
          {manual
            ?.filter((section) => section.is_fault)
            .map((section) => (
              <option key={section.id} value={section.id}>
                {section.title}
              </option>
            ))}
          <option value="other">Something else</option>
        </select>
      </Field>
      <Field name="What did you do?">
        <textarea
          className={field}
          rows={3}
          required
          minLength={3}
          value={report}
          onChange={(event) => setReport(event.target.value)}
        />
      </Field>
      <Button tone="primary" type="submit" className="max-sm:w-full">
        Finish work
      </Button>
      <p className="text-soft">
        The order closes by itself once the readings are back to normal. If they stay abnormal, it
        comes back to you.
      </p>
    </form>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="text-2xl">{title}</h2>
      {children}
    </section>
  );
}

export default function WorkOrder({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const me = useMe();
  const {
    data: order,
    error,
    mutate,
  } = useApi<OrderDetail>(`/work-orders/${id}`, {
    refreshInterval: 5000,
  });
  const [problem, setProblem] = useState("");
  const [note, setNote] = useState("");
  if (!order) return error ? <Problem>{error.message}</Problem> : <Loading />;

  const act: Act = async (path, body, method = "POST") => {
    setProblem("");
    try {
      const next = await api<OrderDetail>(`/work-orders/${id}${path}`, method, body ?? {});
      await mutate(next, { revalidate: false });
    } catch (failure) {
      setProblem((failure as ApiError).message);
    }
  };

  const planner = me.role === "planner";
  const mine = planner || order.technician_id === me.id;
  const done = order.status === "closed" || order.status === "cancelled";
  const waiting = order.status === "planned" || order.status === "assigned";
  const diagnosis = order.incident?.diagnosis;
  const right = order.found && diagnosis?.fault === order.found;

  return (
    <>
      <p>
        <Link href="/work" className={link}>
          Work orders
        </Link>
      </p>
      <div className="mt-2 flex items-start gap-4">
        <span className="mt-1">
          <Priority value={order.priority} />
        </span>
        <div>
          <h1 className="text-3xl tracking-tight sm:text-4xl">{order.title}</h1>
          <p className="mt-1 text-lg">
            <Link href={`/machines/${order.asset_id}`} className={link}>
              {order.asset_name} {order.asset_id}
            </Link>
            , {order.site}
          </p>
        </div>
      </div>

      <dl className="mt-6 grid grid-cols-2 gap-x-6 gap-y-4 border-y border-line bg-panel px-4 py-4 sm:flex sm:flex-wrap sm:gap-x-14 sm:px-6">
        <div>
          <dt className="text-soft">Status</dt>
          <dd className="text-lg font-semibold">{STATUS[order.status]}</dd>
        </div>
        <div>
          <dt className="text-soft">{done ? "Closed" : "Urgency"}</dt>
          <dd className="flex items-center gap-2 text-lg font-semibold">
            {!done && order.status !== "checking" && overdue(order) && (
              <Mark state="limit" size={15} />
            )}
            {done
              ? order.closed_at
                ? moment(order.closed_at)
                : "Not carried out"
              : order.status === "checking"
                ? PRIORITY[order.priority]
                : due(order)}
          </dd>
        </div>
        <div>
          <dt className="text-soft">Technician</dt>
          <dd className="text-lg font-semibold">{order.technician ?? "Nobody yet"}</dd>
        </div>
        <div>
          <dt className="text-soft">Expected time</dt>
          <dd className="text-lg font-semibold">{order.hours} h</dd>
        </div>
      </dl>

      {problem && (
        <div className="mt-6">
          <Problem>{problem}</Problem>
        </div>
      )}
      {order.status === "checking" && (
        <p role="status" className="mt-6 max-w-prose text-lg">
          The repair is done. Millwright now watches the readings and closes this order as soon as
          they are back to normal.
        </p>
      )}
      {order.reopened > 0 && !done && (
        <p className="mt-6 flex max-w-prose gap-2.5 text-lg">
          <span className="mt-1">
            <Mark state="drift" />
          </span>
          This order came back {count(order.reopened, "time")}, because the readings stayed abnormal
          after the repair.
        </p>
      )}

      <div className="mt-9 grid gap-x-16 gap-y-11 lg:grid-cols-[1.5fr_1fr]">
        <div className="space-y-11">
          {diagnosis && (
            <Block title="Why this repair">
              <div className="mt-3">
                <Reasons diagnosis={diagnosis} />
              </div>
            </Block>
          )}
          <Block title="Steps">
            {diagnosis?.stop_machine && !done && (
              <p className="mt-2 font-semibold">The machine has to be stopped for this repair.</p>
            )}
            <Steps order={order} act={act} active={mine && order.status === "started"} />
            {order.status === "assigned" && mine && (
              <Button tone="primary" className="mt-5 max-sm:w-full" onClick={() => act("/start")}>
                Start work
              </Button>
            )}
          </Block>
          {order.status === "started" && mine && (
            <Block title="Finish">
              <Finish order={order} act={act} />
            </Block>
          )}
          {order.report && (
            <Block title="Report">
              <p className="mt-2 max-w-prose">{order.report}</p>
              <p className="mt-2 text-soft">
                Cause found:{" "}
                {order.found === "other" ? "something else" : <Source section={order.found!} />}
                {right && ", as diagnosed"}
                {!right && diagnosis?.fault && `. The diagnosis was ${faultName(diagnosis.fault)}`}
              </p>
            </Block>
          )}
        </div>

        <div className="space-y-11">
          {planner && waiting && (
            <Block title={order.technician ? "Technician" : "Who should go?"}>
              <Assign key={order.status} order={order} act={act} />
            </Block>
          )}
          {order.incident && (
            <Block title={done ? "What the sensors showed" : "What the sensors show"}>
              <div className="mt-3">
                <Symptoms incident={order.incident} />
              </div>
            </Block>
          )}
          <Block title="Bring along">
            <ul className="mt-2 list-disc space-y-1 pl-5 marker:text-soft">
              {order.parts.map((part) => (
                <li key={part}>{part}</li>
              ))}
            </ul>
            {order.parts.length === 0 && <p className="text-soft">No spare parts needed</p>}
            {order.skills.length > 0 && (
              <p className="mt-2 text-soft">Skills needed: {skillNames(order.skills)}</p>
            )}
          </Block>
          <Block title="Log">
            <ul className="mt-2 space-y-3">
              {order.log.map((entry, index) => (
                <li key={index}>
                  <p>{entry.text}</p>
                  <p className="text-soft">
                    {entry.author}, {moment(entry.at)}
                  </p>
                </li>
              ))}
            </ul>
            {order.log.length === 0 && <p className="text-soft">Nothing has happened yet</p>}
            {mine && !done && (
              <form
                className="mt-4 flex gap-2"
                onSubmit={async (event) => {
                  event.preventDefault();
                  await act("/notes", { text: note });
                  setNote("");
                }}
              >
                <input
                  className={field}
                  required
                  aria-label="Note"
                  placeholder="Add a note"
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                />
                <Button type="submit">Add</Button>
              </form>
            )}
          </Block>
        </div>
      </div>
    </>
  );
}
