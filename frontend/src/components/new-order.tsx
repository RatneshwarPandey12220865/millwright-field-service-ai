"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, ApiError, useApi } from "@/lib/api";
import { PRIORITY, SKILL } from "@/lib/format";
import type { Asset, OrderDetail } from "@/lib/types";
import { Button, Field, field, Problem } from "./ui";

/** Work that no sensor asked for, such as routine maintenance. */
export function NewOrder({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const { data: assets } = useApi<Asset[]>("/assets");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name));
    setBusy(true);
    try {
      const order = await api<OrderDetail>("/work-orders", "POST", {
        asset_id: text("asset"),
        title: text("title"),
        priority: Number(form.get("priority")),
        skills: form.getAll("skill"),
        hours: Number(form.get("hours")),
        steps: text("steps")
          .split("\n")
          .map((step) => step.trim())
          .filter(Boolean),
      });
      router.push(`/work/${order.id}`);
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={create} className="mt-6 border border-line bg-panel p-4 sm:p-6">
      <h2 className="text-xl">New work order</h2>
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Field name="Machine">
          <select className={field} name="asset" required defaultValue="">
            <option value="" disabled>
              Choose a machine
            </option>
            {assets?.map((asset) => (
              <option key={asset.id} value={asset.id}>
                {asset.id} {asset.name}, {asset.site}
              </option>
            ))}
          </select>
        </Field>
        <Field name="What needs to be done?">
          <input
            className={field}
            name="title"
            required
            minLength={3}
            maxLength={120}
            placeholder="Change the oil"
          />
        </Field>
        <Field name="How soon?">
          <select className={field} name="priority" defaultValue="4">
            {Object.entries(PRIORITY).map(([value, name]) => (
              <option key={value} value={value}>
                {name}
              </option>
            ))}
          </select>
        </Field>
        <Field name="Expected hours">
          <input
            className={field}
            name="hours"
            type="number"
            min="0.5"
            max="40"
            step="0.5"
            defaultValue="1"
            required
          />
        </Field>
        <Field name="Steps, one per line">
          <textarea className={field} name="steps" rows={4} />
        </Field>
        <fieldset>
          <legend className="mb-1 font-semibold">Skills needed</legend>
          {Object.entries(SKILL).map(([value, name]) => (
            <label key={value} className="flex min-h-9 items-center gap-2.5">
              <input type="checkbox" name="skill" value={value} className="size-5 accent-act" />
              {name}
            </label>
          ))}
        </fieldset>
      </div>
      <p className="mt-3 text-soft">
        The lock-out step from the machine&apos;s manual is always added as the first step.
      </p>
      <div className="mt-4 space-y-4">
        <Problem>{problem}</Problem>
        <div className="flex gap-3">
          <Button tone="primary" type="submit" disabled={busy}>
            Create work order
          </Button>
          <Button onClick={onClose}>Cancel</Button>
        </div>
      </div>
    </form>
  );
}
