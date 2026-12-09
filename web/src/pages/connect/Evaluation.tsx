import { useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useMissingLinkEval } from "../../api/hooks";
import { Dialog } from "../../components/Dialog";
import { NoIndexOr } from "../../components/NoIndex";

// Open while ?evaluate=1 is in the URL, so Back closes it.
const PARAM = "evaluate";

export function useEvaluateParam() {
  const [params, setParams] = useSearchParams();
  const set = (on: boolean) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (on) next.set(PARAM, "1");
      else next.delete(PARAM);
      return next;
    });
  return { open: params.get(PARAM) === "1", set };
}

export function EvaluateButton() {
  const { set } = useEvaluateParam();
  return (
    <button type="button" className="link-button" onClick={() => set(true)}>
      Evaluate the suggestions
    </button>
  );
}

// The evaluation window, when the URL asks for it. Only then is the evaluation fetched.
export function Evaluation() {
  const { open, set } = useEvaluateParam();
  if (!open) return null;
  return (
    <Dialog title="How good are the suggested links?" onClose={() => set(false)}>
      <EvaluationBody />
    </Dialog>
  );
}

const pct = (r: S["RecallAtK"]) => `${Math.round(r.recall * 100)}%`;

// How well the missing link suggestions find the typed relations already written,
// each treated in turn as unwritten: the baseline for later relation features.
function EvaluationBody() {
  const q = useMissingLinkEval();
  const e = q.data;
  return (
    <div className="evaluation">
      <p className="muted">
        If you hadn't written your typed relations, how many would Suggested links have offered in a note's top 5, 10, or 20?
        Each relation is treated in turn as unwritten, and the note it points to is looked for in its note's suggestions.
      </p>
      {q.isPending ? <p className="muted loading">Loading…</p> : null}
      {q.isError ? <NoIndexOr error={q.error} /> : null}
      {e ? (
        <>
          <dl className="facts">
            {e.recall.map((r) => (
              <div key={r.k}>
                <dt>Recall@{r.k}</dt>
                <dd>
                  {pct(r)} <span className="muted">({r.found} of {e.evaluated})</span>
                </dd>
              </div>
            ))}
            <div>
              <dt>Relations</dt>
              <dd>
                {e.evaluated} evaluated <span className="muted">({e.not_embedded} touch a note without chunks)</span>
              </dd>
            </div>
            <div>
              <dt>Model</dt>
              <dd>{e.model ?? "none"}</dd>
            </div>
          </dl>
          {e.by_relation.length ? (
            <table>
              <caption className="visually-hidden">Recall by relation</caption>
              <thead>
                <tr>
                  <th>Relation</th>
                  <th className="num">Evaluated</th>
                  {e.recall.map((r) => (
                    <th key={r.k} className="num">@{r.k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {e.by_relation.map((rel) => (
                  <tr key={rel.relation}>
                    <td>{rel.relation}</td>
                    <td className="num">{rel.evaluated}</td>
                    {rel.recall.map((r) => (
                      <td key={r.k} className="num">
                        {r.found} <span className="muted">({pct(r)})</span>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
