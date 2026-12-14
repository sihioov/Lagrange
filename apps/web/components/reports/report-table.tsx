import type { ReactNode } from "react";

export function ReportTable({ children }: { readonly children: ReactNode }) {
  return (
    <div className="data-table-wrap">
      {/* biome-ignore lint/a11y/noNoninteractiveTabindex: Focus the table so arrow keys can scroll its columns. */}
      <table tabIndex={0}>{children}</table>
    </div>
  );
}
