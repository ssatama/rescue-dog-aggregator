import React from "react";

export function FilterHeading({ id, children }: { id?: string; children: React.ReactNode }): React.JSX.Element {
  return (
    <h3 id={id} className="text-sm font-semibold text-ink">
      {children}
    </h3>
  );
}
