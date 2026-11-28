import type { S } from "../api/client";
import { fold, noteName } from "../names";
import { NoteLink } from "./NoteLink";

type Node = S["TreeNode"];

export function containsMatch(node: Node, needle: string): boolean {
  return fold(noteName(node.path)).includes(needle) || node.children.some((c) => containsMatch(c, needle));
}

// A collapsible hierarchy tree; with a filter, branches leading to a match open.
export function Tree({ node, needle, depth = 0 }: { node: Node; needle: string; depth?: number }) {
  const match = needle !== "" && fold(noteName(node.path)).includes(needle);
  const leadsToMatch = needle !== "" && node.children.some((c) => containsMatch(c, needle));
  const rel = node.relation ? <span className="relation">{node.relation}</span> : null;
  const label = (
    <span className={match ? "tree-label match" : "tree-label"}>
      <NoteLink path={node.path} showLabel={false} />
      {rel}
    </span>
  );
  if (node.children.length === 0) return <li className="tree-leaf">{label}</li>;
  return (
    <li>
      <details open={depth === 0 || leadsToMatch} key={needle ? `f-${leadsToMatch}` : "all"}>
        <summary>
          {label}
          <span className="muted tree-size">{node.children.length}</span>
        </summary>
        <ul>
          {node.children.map((c) => (
            <Tree key={`${c.path}-${c.relation}`} node={c} needle={needle} depth={depth + 1} />
          ))}
        </ul>
      </details>
    </li>
  );
}
