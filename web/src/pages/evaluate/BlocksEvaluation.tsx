import type { S } from "../../api/client";
import { useBlocksEval } from "../../api/hooks";
import { Dialog } from "../../components/Dialog";
import { NoIndexOr } from "../../components/NoIndex";
import { useEvaluateParam } from "../connect/Evaluation";

export function EvaluateBlocksButton() {
  const { set } = useEvaluateParam();
  return (
    <button type="button" className="link-button" onClick={() => set(true)}>
      Evaluate the block matching
    </button>
  );
}

// The evaluation window, while ?evaluate=1 is in the URL. Only then is it fetched.
export function BlocksEvaluation() {
  const { open, set } = useEvaluateParam();
  if (!open) return null;
  return (
    <Dialog title="How good is the block matching?" onClose={() => set(false)}>
      <Body />
    </Dialog>
  );
}

const pct = (r: S["RecallAtK"]) => `${Math.round(r.recall * 100)}%`;
const score = (v: number | null) => (v === null ? "–" : v.toFixed(3));

function Spread({ s }: { s: S["ScoreSpread"] }) {
  return (
    <>
      {score(s.p10)} <span className="muted">·</span> {score(s.median)} <span className="muted">·</span> {score(s.p90)}{" "}
      <span className="muted">({s.count})</span>
    </>
  );
}

function Recall({ recall, of }: { recall: S["RecallAtK"][]; of: number }) {
  return (
    <>
      {recall.map((r, i) => (
        <span key={r.k}>
          {i ? <span className="muted"> · </span> : null}@{r.k} {pct(r)}
        </span>
      ))}{" "}
      <span className="muted">(of {of})</span>
    </>
  );
}

// On the blocks you already linked to one note: does that note come first by the vectors alone,
// and how do its scores compare with the best other note's? This is what min_score is set from.
function Body() {
  const q = useBlocksEval();
  const e = q.data;
  return (
    <div className="evaluation">
      <p className="muted">
        Each block that already links one Evergreen note is matched as if it didn't: is that note first among the closest
        ones? Choose the similar cut-off (<code>blocks.min_score</code>) between the linked note's scores and the best other
        note's.
      </p>
      {q.isPending ? <p className="muted loading">Loading…</p> : null}
      {q.isError ? <NoIndexOr error={q.error} /> : null}
      {e ? (
        <dl className="facts">
          <div>
            <dt>Blocks</dt>
            <dd>
              {e.blocks} in {e.notes} notes <span className="muted">({e.short} short and unlinked)</span>
            </dd>
          </div>
          <div>
            <dt>Linked note first</dt>
            <dd>
              <Recall recall={e.recall} of={e.evaluated} />
            </dd>
          </div>
          <div>
            <dt>Linked note's score</dt>
            <dd>
              <Spread s={e.linked_score} /> <span className="muted">10th percentile · median · 90th</span>
            </dd>
          </div>
          <div>
            <dt>Best other note's score</dt>
            <dd>
              <Spread s={e.best_other_score} />
            </dd>
          </div>
          <div>
            <dt>Unlinked blocks marked similar</dt>
            <dd>
              {e.unlinked_similar} of {e.unlinked} <span className="muted">at min_score {e.min_score.toFixed(2)}</span>
            </dd>
          </div>
          <div>
            <dt>Short blocks (under {e.min_tokens} tokens)</dt>
            <dd>
              <Recall recall={e.short_recall} of={e.short_evaluated} />
            </dd>
          </div>
        </dl>
      ) : null}
    </div>
  );
}
