"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import styles from "./detail.module.css";

export function StockBetaDetailRefreshButton({
  refreshLabel,
  refreshingLabel,
}: {
  readonly refreshLabel: string;
  readonly refreshingLabel: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  return (
    <button
      aria-busy={pending}
      className={styles["detailRefreshButton"]}
      data-testid="stock-beta-detail-refresh"
      disabled={pending}
      onClick={() => startTransition(() => router.refresh())}
      type="button"
    >
      {pending ? refreshingLabel : refreshLabel}
    </button>
  );
}
