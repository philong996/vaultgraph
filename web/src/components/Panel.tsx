import { type ReactNode, useId } from "react";

// A framed component: a header band with its title (and optional controls), then its body.
// Every block of information on a page sits in one, so the eye sees where each starts and ends.
export function Panel({
  title,
  count,
  actions,
  flush = false,
  className,
  children,
}: {
  title: ReactNode;
  count?: number | string;
  actions?: ReactNode;
  flush?: boolean; // the body holds a table or list that runs to the panel's edges
  className?: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <section className={className ? `panel ${className}` : "panel"} aria-labelledby={id}>
      <header className="panel-head">
        <h2 id={id}>{title}</h2>
        {count !== undefined ? <span className="count">{count}</span> : null}
        {actions ? <div className="panel-actions">{actions}</div> : null}
      </header>
      <div className={flush ? "panel-body flush" : "panel-body"}>{children}</div>
    </section>
  );
}
