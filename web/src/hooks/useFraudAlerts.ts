import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { useToast } from "@/components/ui/Toast";
import { api, API_BASE, session } from "@/lib/api";
import { formatINR } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { RiskLevel } from "@/types";

export interface FraudAlert {
  type: "fraud_alert";
  id: string;
  description: string;
  amount: number;
  category: string;
  risk_level: RiskLevel;
  fraud_score: number;
  source: "manual" | "bank_sync";
  occurred_at: string;
  factors: { label: string; contribution: number; direction: string }[];
}

type ServerMessage =
  | FraudAlert
  | { type: "hello"; backlog: FraudAlert[] }
  | { type: "pong" };

export type LiveStatus = "connecting" | "live" | "offline";

function wsUrl(ticket: string): string {
  const path = `${API_BASE}/ws/alerts?ticket=${encodeURIComponent(ticket)}`;
  if (/^https?:\/\//.test(API_BASE)) return path.replace(/^http/, "ws"); // API on another origin
  return `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${path}`;
}

/** Keeps one authenticated WebSocket open (ticket auth, exponential-backoff reconnect, keep-alive ping). */
export function useFraudAlerts(): LiveStatus {
  const qc = useQueryClient();
  const toast = useToast();
  const toastRef = useRef(toast);
  toastRef.current = toast;
  const [status, setStatus] = useState<LiveStatus>("connecting");

  useEffect(() => {
    if (session.isGuest) {
      setStatus("live");
      return;
    }
    let stopped = false;
    let sock: WebSocket | null = null;
    let retry = 0;
    let ping: ReturnType<typeof setInterval> | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const seen = new Set<string>();

    const notify = (a: FraudAlert) => {
      if (seen.has(a.id)) return;
      seen.add(a.id);
      const bank = a.source === "bank_sync";
      toastRef.current.push({
        tone: bank && a.risk_level === "CRITICAL" ? "error" : "warn",
        title: bank ? `${a.risk_level} fraud alert · bank` : `${a.risk_level} risk estimate`,
        body: `${a.description} · ${formatINR(a.amount)} · ${a.fraud_score.toFixed(1)}%${bank ? " risk" : " (manual entry, estimate)"}`,
      });
    };

    const refresh = () => void qc.invalidateQueries({ queryKey: qk.transactions });

    const later = () => {
      if (stopped) return;
      setStatus("offline");
      timer = setTimeout(() => void connect(), Math.min(30_000, 1_000 * 2 ** retry++));
    };

    const connect = async () => {
      if (stopped) return;
      setStatus("connecting");
      let s: WebSocket;
      try {
        const { ticket } = await api<{ ticket: string }>("/ws/ticket", { method: "POST" });
        if (stopped) return;
        s = new WebSocket(wsUrl(ticket));
      } catch {
        later();
        return;
      }
      sock = s;

      s.onopen = () => {
        retry = 0;
        setStatus("live");
        ping = setInterval(() => {
          if (s.readyState === WebSocket.OPEN) s.send("ping");
        }, 25_000);
      };

      s.onmessage = (ev) => {
        let m: ServerMessage;
        try {
          m = JSON.parse(ev.data as string) as ServerMessage;
        } catch {
          return;
        }
        if (m.type === "fraud_alert") {
          notify(m);
          refresh();
        } else if (m.type === "hello") {
          // catch up on alerts missed while disconnected (last 2 minutes only)
          m.backlog
            .filter((a) => Date.now() - Date.parse(a.occurred_at) < 120_000)
            .forEach(notify);
          refresh();
        }
      };

      s.onclose = () => {
        clearInterval(ping);
        later();
      };
    };

    void connect();

    return () => {
      stopped = true;
      clearInterval(ping);
      clearTimeout(timer);
      sock?.close();
    };
  }, [qc]);

  return status;
}