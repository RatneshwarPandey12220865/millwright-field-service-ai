"use client";

import Link from "next/link";
import { useState } from "react";
import { NewOrder } from "@/components/new-order";
import { useMe } from "@/components/shell";
import { Button, Loading, Mark, Priority, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import { due, moment, overdue, STATUS } from "@/lib/format";
import type { Order } from "@/lib/types";

const VIEWS = [
  ["mine", "My jobs", "?mine=true"],
  ["open", "All open", ""],
  ["closed", "Closed", "?closed=true"],
] as const;

function Row({ order }: { order: Order }) {
  const closed = order.status === "closed" || order.status === "cancelled";
  const late = !closed && order.status !== "checking" && overdue(order);
  return (
    <li className="relative grid grid-cols-[2rem_1fr] gap-x-4 px-3 py-4 hover:bg-panel sm:grid-cols-[2rem_1.4fr_1fr_11rem] sm:items-center sm:px-4">
      <Priority value={order.priority} />
      <div>
        <Link
          href={`/work/${order.id}`}
          className="text-lg font-semibold after:absolute after:inset-0 hover:underline"
        >
          {order.title}
        </Link>
        <p className="text-soft">
          {order.asset_name} {order.asset_id}, {order.site}
        </p>
      </div>
      <p className="max-sm:col-start-2 max-sm:mt-1.5">
        {STATUS[order.status]}
        {order.technician && <span className="text-soft">, {order.technician}</span>}
      </p>
      <p className="flex items-center gap-2 max-sm:col-start-2 sm:justify-end">
        {late && <Mark state="limit" size={15} />}
        {closed ? moment(order.closed_at ?? order.created_at) : due(order)}
      </p>
    </li>
  );
}

export default function Work() {
  const me = useMe();
  const views = me.role === "technician" ? VIEWS : VIEWS.slice(1);
  const [view, setView] = useState<string>(views[0]![0]);
  const [adding, setAdding] = useState(false);
  const query = VIEWS.find(([key]) => key === view)![2];
  const { data: orders, error } = useApi<Order[]>(`/work-orders${query}`, {
    refreshInterval: 5000,
  });

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl tracking-tight sm:text-4xl">Work orders</h1>
        {me.role === "planner" && !adding && (
          <Button onClick={() => setAdding(true)}>New work order</Button>
        )}
      </div>
      {adding && <NewOrder onClose={() => setAdding(false)} />}
      <div className="mt-6 flex gap-6 border-b border-line" role="group" aria-label="Show">
        {views.map(([key, name]) => (
          <button
            key={key}
            type="button"
            aria-pressed={view === key}
            onClick={() => setView(key)}
            className="-mb-px min-h-11 border-b-4 border-transparent text-lg text-soft hover:text-ink aria-pressed:border-ink aria-pressed:font-semibold aria-pressed:text-ink"
          >
            {name}
          </button>
        ))}
      </div>
      {!orders ? (
        error ? (
          <div className="mt-6">
            <Problem>{error.message}</Problem>
          </div>
        ) : (
          <Loading />
        )
      ) : orders.length === 0 ? (
        <p className="py-14 text-lg text-soft">
          {view === "mine"
            ? "You have no open jobs. New ones appear here as soon as the planner assigns them."
            : view === "open"
              ? "No open work. A work order appears here when a machine starts to drift."
              : "No work order has been closed yet."}
        </p>
      ) : (
        <ul className="divide-y divide-line border-b border-line">
          {orders.map((order) => (
            <Row key={order.id} order={order} />
          ))}
        </ul>
      )}
    </>
  );
}
