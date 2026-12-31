export type State = "ok" | "drift" | "limit";
export type OrderStatus = "planned" | "assigned" | "started" | "checking" | "closed" | "cancelled";

export interface Me {
  id: string;
  name: string;
  email: string;
  role: "planner" | "technician";
}

export interface Sensor {
  kind: string;
  name: string;
  unit: string;
  decimals: number;
  value: number | null;
  state: State;
  low: number | null;
  high: number | null;
  normal_low: number | null;
  normal_high: number | null;
  seen_at: string | null;
}

export interface Asset {
  id: string;
  name: string;
  site: string;
  model: string;
  model_name: string;
  criticality: number;
  online: boolean;
  state: State;
  incident_id: string | null;
  work_order_id: number | null;
  sensors: Sensor[];
}

export interface Point {
  at: string;
  value: number;
  low: number;
  high: number;
  expected_low: number | null;
  expected_high: number | null;
}

export interface Symptom {
  kind: string;
  name: string;
  unit: string;
  direction: "rises" | "falls";
  since: string;
  value: number;
  expected: number | null;
  limit: boolean;
}

export interface Diagnosis {
  fault: string | null;
  summary: string;
  confidence: "high" | "medium" | "low";
  evidence: { section: string; quote: string }[];
  ruled_out: { section: string; reason: string }[];
  stop_machine: boolean;
}

export interface Incident {
  id: string;
  asset_id: string;
  asset_name: string;
  status: "open" | "dismissed" | "resolved";
  limit_breached: boolean;
  symptoms: Symptom[];
  opened_at: string;
  closed_at: string | null;
  dismiss_reason: string | null;
  diagnosis: Diagnosis | null;
  diagnosed_at: string | null;
  error: string | null;
  model: string | null;
  work_order_id: number | null;
}

export interface Order {
  id: number;
  title: string;
  asset_id: string;
  asset_name: string;
  site: string;
  priority: number;
  status: OrderStatus;
  due_at: string;
  created_at: string;
  closed_at: string | null;
  technician: string | null;
  technician_id: string | null;
  hours: number;
}

export interface OrderDetail extends Order {
  model: string;
  skills: string[];
  steps: { text: string; done: boolean }[];
  parts: string[];
  log: { at: string; author: string; text: string }[];
  found: string | null;
  report: string | null;
  reopened: number;
  incident: Incident | null;
}

export interface Candidate {
  id: string;
  name: string;
  site: string;
  on_shift: boolean;
  skills: string[];
  missing_skills: string[];
  travel_minutes: number;
  open_hours: number;
  visits: number;
}

export interface Section {
  id: string;
  model: string;
  key: string;
  title: string;
  text: string;
  is_fault: boolean;
}

interface Share {
  count: number;
  of: number;
}

export interface Performance {
  on_time: Share;
  first_visit: Share;
  diagnosis_right: Share;
  before_limit: Share;
  hours_to_repair: number;
  evaluations: {
    detection: {
      faults: number;
      healthy_days: number;
      methods: {
        key: string;
        name: string;
        found: number;
        early: number;
        lead_hours: number | null;
        false_alarms: number;
      }[];
    } | null;
    diagnosis: {
      model: string;
      stages: { stage: string; cases: number; accuracy: number }[];
      misses: string[];
    } | null;
  };
}
