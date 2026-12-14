import type { ReactNode } from "react";

export function ReportTable({ children }: { readonly children: ReactNode }) {
  return (
    <div className="data-table-wrap">
      <table>{children}</table>
    </div>
  );
}
