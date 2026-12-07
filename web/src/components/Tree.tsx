import type { S } from "../api/client";
import { matchesWords, noteName } from "../names";
import { NoteLink } from "./NoteLink";

type Node = S["TreeNode"];

// `needle` is the filter's words (searchWords): every one must be in the note's name.
export function containsMatch(node: Node, needle: string[]): boolean {
  return matchesWords(noteName(node.path), needle) || node.children.some((c) => containsMatch(c, needle));
}

// A collapsible hierarchy tree; with a filter, branches leading to a match open.
export function Tree({ node, needle, depth = 0 }: { node: Node; needle: string[]; depth?: number }) {
  const match = needle.length > 0 && matchesWords(noteName(node.path), needle);
  const leadsToMatch = needle.length > 0 && node.children.some((c) => containsMatch(c, needle));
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
      <details open={depth === 0 || leadsToMatch} key={needle.length ? `f-${leadsToMatch}` : "all"}>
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
