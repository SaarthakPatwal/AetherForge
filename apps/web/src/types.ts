// The shapes of the API's answers. They mirror apps/api/src/aetherforge_api/schemas.

export type Workflow = "question" | "risk" | "repair";
export type Mode = "model" | "rules" | "tool";

export interface Limits {
  max_duration_seconds: number;
  max_retries: number;
  max_tool_calls: number;
}

export interface Member {
  agent: string;
  capability: string;
  mode: Mode;
}

/** One report type for all three workflows; each fills in its own fields. */
export interface Report {
  issues?: string[];
  team?: Member[];
  confidence?: "low" | "moderate" | "high";
  confidence_reasons?: string[];
  cited_evidence?: string[];
  // Repository question
  repository?: string;
  commit?: string;
  cause?: string | null;
  files?: string[];
  suggested_change?: string;
  challenge?: string | null;
  verdict?: "pass" | "concern" | null;
  // Risk investigation
  insight?: string;
  severity?: string;
  contradictions?: { statements: string[]; evidence_ids: string[] }[];
  unsupported_claims?: string[];
  open_questions?: string[];
}

export interface Run {
  id: string;
  workflow: Workflow;
  objective: string;
  status: string;
  parent_run_id: string | null;
  options: { repository_url?: string };
  created_at: string;
  ended_at: string | null;
  report: Report | null;
  max_tool_calls: number;
}

export interface Assignment {
  agent_id: string;
  selection_reason: string;
  status: string;
  assigned_at: string;
}

export interface Task {
  id: string;
  title: string;
  description: string;
  required_capabilities: string[];
  status: string;
  optional: boolean;
  dependencies: string[];
  assignments: Assignment[];
}

export interface Finding {
  task_id: string;
  agent_name: string;
  execution_mode: Mode;
  kind: string;
  summary: string;
  citations: string[];
  confidence: string;
}

export interface Call {
  agent_name: string;
  kind: "tool" | "model";
  name: string;
  succeeded: boolean;
  duration_ms: number;
  detail: string;
  input_tokens: number;
  output_tokens: number;
}

export interface Evidence {
  citation_id: string | null;
  kind: string;
  source_ref: string;
  summary: string;
  details: { text?: string };
}

export interface RunEvent {
  sequence: number;
  event_type: string;
  summary: string;
  occurred_at: string;
}

export interface Patch {
  summary: string;
  diff: string;
}

export interface TestResult {
  phase: string;
  exit_code: number;
  output: string;
}

export interface AutomatedReview {
  verdict: "pass" | "concern";
  summary: string;
  reviewer_model: string;
}

export interface Decision {
  decision: "approve" | "reject" | "investigate";
  comment: string;
}

export interface AgentCard {
  id: string;
  name: string;
  capabilities: string[];
  description: string;
  execution_mode: Mode;
}

/** An agent this person created. */
export interface OwnAgent {
  id: string;
  name: string;
  version: string;
  description: string;
  instructions: string;
  may_search: boolean;
}

export interface Repository {
  id: string;
  display_name: string;
}

export interface RepairCase {
  id: string;
  title: string;
  objective: string;
  is_local_project: boolean;
}

export interface RiskCase {
  id: string;
  title: string;
  signal: string;
}

export interface Runtime {
  model_provider: string;
  model_name: string;
  model_is_local: boolean;
  embedding_model: string;
  source_may_leave_machine: boolean;
  router_configured: boolean;
  router_ready: boolean;
  repair_enabled: boolean;
  worker_starts_itself: boolean;
}

export interface Identity {
  mode: string;
  username: string | null;
}
