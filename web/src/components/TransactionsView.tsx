import { useToast } from "@/components/ui/Toast";
import { useDeleteTransaction, useTransactions } from "@/lib/queries";
import type { Transaction } from "@/types";
import { TransactionLedger } from "./TransactionLedger";

/** Full ledger with filters and search. Click a row to open its 420px ML diagnostics drawer. */
export function TransactionsView({ onInspect }: { onInspect?: (tx: Transaction) => void }) {
  const { data = [], isPending } = useTransactions();
  const del = useDeleteTransaction();
  const toast = useToast();
  return (
    <TransactionLedger
      transactions={data}
      loading={isPending}
      onInspect={onInspect}
      onDelete={(id) =>
        del.mutate(id, {
          onSuccess: () => toast.push({ tone: "info", title: "Transaction deleted" }),
          onError: () => toast.push({ tone: "error", title: "Couldn't delete", body: "Nothing was changed." }),
        })
      }
    />
  );
}
