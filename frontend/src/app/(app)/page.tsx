"use client";

import Link from "next/link";
import { Indicator } from "@/components/indicator";
import { link, Loading, Mark, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import { count, STATUS } from "@/lib/format";
import type { Asset, Order } from "@/lib/types";

function Machine({ asset, order }: { asset: Asset; order?: Order }) {
  const calm = asset.state === "ok";
  return (
    <li
      className={`grid content-start gap-x-4 gap-y-5 p-4 sm:grid-cols-[11.5rem_1fr] sm:p-5 ${
        calm && !order ? "" : "bg-panel"
      }`}
    >
      <div>
        <h3 className="flex items-center gap-2 text-xl">
          <Mark state={asset.state} size={20} />
          <Link href={`/machines/${asset.id}`} className="hover:underline">
            {asset.name}
          </Link>
        </h3>
        <p className="text-soft">
          {asset.id}, {asset.model_name}
        </p>
        {!asset.online && <p className="mt-2 font-semibold">Sends no readings</p>}
        {order ? (
          <p className="mt-3">
            <Link href={`/work/${order.id}`} className={`${link} font-semibold`}>
              {order.title}
            </Link>
            <span className="block">
              {STATUS[order.status]}
              {order.technician && `, ${order.technician}`}
            </span>
          </p>
        ) : (
          asset.incident_id && <p className="mt-3">Looking for the cause in the manual</p>
        )}
      </div>
      {/* On a phone only the machines that need attention are worth the space. */}
      <div className={`flex flex-wrap gap-y-4 max-sm:gap-x-1 ${calm ? "max-sm:hidden" : ""}`}>
        {asset.sensors.map((sensor) => (
          <Indicator key={sensor.kind} sensor={sensor} />
        ))}
      </div>
    </li>
  );
}

export default function Plant() {
  const { data: assets, error } = useApi<Asset[]>("/assets", { refreshInterval: 5000 });
  const { data: orders } = useApi<Order[]>("/work-orders", { refreshInterval: 5000 });
  if (!assets) return error ? <Problem>{error.message}</Problem> : <Loading />;
  const sites = Map.groupBy(assets, (asset) => asset.site);
  const abnormal = assets.filter((asset) => asset.state !== "ok").length;
  const orderOf = (asset: Asset) => orders?.find((order) => order.id === asset.work_order_id);

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-3">
        <h1 className="text-3xl tracking-tight sm:text-4xl">
          {abnormal
            ? `${count(abnormal, "machine needs", "machines need")} attention`
            : "All machines run normally"}
        </h1>
        <ul className="flex flex-wrap gap-x-6 gap-y-1 text-soft">
          <li className="flex items-center gap-2">
            <span aria-hidden className="h-4 w-3 bg-band" />
            Normal at this load
          </li>
          <li className="flex items-center gap-2">
            <span aria-hidden className="h-[1.5px] w-4 bg-ink" />
            Alarm limit
          </li>
          <li className="flex items-center gap-2">
            <Mark state="drift" size={15} />
            Drifting
          </li>
          <li className="flex items-center gap-2">
            <Mark state="limit" size={15} />
            Beyond the limit
          </li>
        </ul>
      </div>
      {[...sites].map(([site, machines]) => (
        <section key={site} className="mt-9">
          <h2 className="text-xl">{site}</h2>
          <ul className="mt-3 grid gap-px border border-line bg-line *:bg-room xl:grid-cols-2 [&>.bg-panel]:bg-panel">
            {machines.map((asset) => (
              <Machine key={asset.id} asset={asset} order={orderOf(asset)} />
            ))}
            {machines.length % 2 === 1 && <li aria-hidden className="hidden xl:block" />}
          </ul>
        </section>
      ))}
    </>
  );
}
