/** Bank-sync API types: the single source of truth (BankConnectCard re-exports BankConnection). */
export type BankConnectionStatus = "PENDING" | "ACTIVE" | "REVOKED" | "EXPIRED";

export interface BankConnection {
  id: string;
  fip_name: string;
  status: BankConnectionStatus;
  last_synced_at: string | null;
  consent_expiry: string;
  fip_id?: string;
  consent_start?: string;
  created_at?: string;
}

export interface ConnectBankResponse {
  consent_id: string;
  redirect_url: string;
  status: string;
}

/** POST /api/bank/sync/{id} only queues a job (HTTP 202). */
export interface SyncQueuedResponse {
  status: "sync_queued" | string;
}