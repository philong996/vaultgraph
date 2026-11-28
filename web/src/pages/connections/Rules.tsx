import { useState } from "react";
import type { S } from "../../api/client";
import { useRules } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { Panel } from "../../components/Panel";
import { QueryState } from "../../components/QueryState";
import { noteName } from "../../names";

type Row = S["RuleRow"];

function CopyLine({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <span className="copy-line">
      <code>{text}</code>
      <button
        type="button"
        className="link-button"
        onClick={async () => {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        }}
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </span>
  );
}

const columns: Column<Row>[] = [
  { key: "a", label: "Note A", value: (r) => noteName(r.a), render: (r) => <NoteLink path={r.a} showLabel={false} /> },
  { key: "b", label: "Through B", value: (r) => noteName(r.b), render: (r) => <NoteLink path={r.b} showLabel={false} /> },
  { key: "suggest", label: "Line to paste into A", value: (r) => r.suggest, render: (r) => <CopyLine text={r.suggest} /> },
];

export function Rules() {
  const q = useRules();
  return (
    <section>
      <p className="lede">Typed relations that follow from the ones you wrote. Nothing is written; paste the line into note A.</p>
      <QueryState query={q}>
        {(rules) => (
          <>
            {rules.map((rule) => (
              <Panel key={rule.rule} title={rule.title} count={rule.rows.length} flush>
                <p className="muted panel-pad panel-note">{rule.pattern}, so A {rule.relation} C.</p>
                {rule.rows.length ? (
                  <DataTable id={rule.rule} rows={rule.rows} columns={columns} rowKey={(r) => `${r.a}|${r.c}`} />
                ) : (
                  <p className="muted panel-pad">No candidates.</p>
                )}
              </Panel>
            ))}
          </>
        )}
      </QueryState>
    </section>
  );
}
