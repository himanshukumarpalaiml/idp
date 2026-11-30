export type Role = "admin" | "student" | "teacher";

export type User = {
  id: number;
  name: string;
  email: string;
  role: Role;
  created_at: string;
};

export type DocumentItem = {
  id: number;
  filename: string;
  page_count: number | null;
  status: "processing" | "ready" | "failed";
  created_at: string;
  task_id: string | null;
  processing_error: string | null;
  vector_index_status: "queued" | "running" | "ready" | "failed" | null;
  vector_index_error: string | null;
};

export type UploadResult = {
  document_id: number;
  task_id: string | null;
  status: DocumentItem["status"];
  filename: string;
  page_count: number | null;
  error?: string | null;
};

export type ChatSource = {
  chunk_id: string;
  file_name: string;
  page_number: number;
  text: string;
  bounding_box: number[] | null;
  header_hierarchy: string[];
};

export type ChatMessage = {
  id: number;
  question: string;
  answer: string;
  confidence_score: number | null;
  sources_json: ChatSource[] | null;
  created_at: string;
};

export type ChatSession = {
  id: number;
  document_id: number;
  title: string;
  created_at: string;
};

export type EvaluationStrategyMetrics = {
  precision_at_5: number;
  recall_at_5: number;
  mrr: number;
  avg_latency_ms: number;
};

export type EvaluationRetrievedChunk = {
  chunk_id: string;
  rank: number;
  is_relevant: boolean;
};

export type EvaluationQueryStrategy = {
  latency_ms: number;
  relevant_retrieved: number;
  reciprocal_rank: number;
  retrieved: EvaluationRetrievedChunk[];
};

export type EvaluationQuery = {
  question: string;
  answer: string | null;
  relevant_chunk_ids: string[];
  strategies: Record<string, EvaluationQueryStrategy>;
};

export type EvaluationReport = {
  document_id: number;
  query_count: number;
  latency_method: string;
  strategies: Record<string, EvaluationStrategyMetrics>;
  queries: EvaluationQuery[];
};
