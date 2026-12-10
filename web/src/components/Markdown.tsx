import type { CSSProperties, ReactNode } from "react";

// Basic Markdown for a passage of a note: bullets, numbered items, tasks, quotes, headings,
// fenced code, and inline bold, italic, strikethrough, highlight, code, wikilinks, embeds and
// links. Each line is indented by its nesting depth, and a wrapped line continues under the
// start of its own text, not under its bullet.

const FENCE = /^\s*(```|~~~)/;
const ITEM = /^([-*+]|\d+[.)])\s+(?:\[(.)\]\s+)?(.*)$/;
const HEADING = /^(#{1,6})\s+(.*)$/;
const QUOTE = /^>\s?(.*)$/;
const TAB = 4;

type Line =
  | { kind: "text"; depth: number; text: string; marker?: string; task?: string; heading?: number; quote?: boolean }
  | { kind: "code"; depth: number; lines: string[] }
  | { kind: "blank" };

function columns(ws: string): number {
  let col = 0;
  for (const c of ws) col = c === "\t" ? col + TAB - (col % TAB) : col + 1;
  return col;
}

// Depth comes from the bullets above: a line indented past a bullet sits inside it, whatever
// width (tabs, two or four spaces) the note uses.
export function parse(source: string): Line[] {
  const out: Line[] = [];
  const open: number[] = []; // the indent columns of the bullets the current line may sit in
  const lines = source.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    if (!raw.trim()) {
      out.push({ kind: "blank" });
      continue;
    }
    const ws = raw.match(/^\s*/)![0];
    const col = columns(ws);
    const body = raw.slice(ws.length);
    // A plain line at a bullet's own indent continues that bullet, unless a blank line ends it.
    const continues = !ITEM.test(body) && out.length > 0 && out[out.length - 1].kind !== "blank";
    while (open.length && (continues ? open[open.length - 1] > col : open[open.length - 1] >= col)) open.pop();
    const depth = open.length;
    if (FENCE.test(body)) {
      const code: string[] = [];
      for (i++; i < lines.length && !FENCE.test(lines[i]); i++) code.push(lines[i].slice(Math.min(ws.length, lines[i].match(/^\s*/)![0].length)));
      out.push({ kind: "code", depth, lines: code });
      continue;
    }
    const item = body.match(ITEM);
    if (item) {
      open.push(col);
      const [, mark, task, text] = item;
      out.push({ kind: "text", depth, text, marker: /\d/.test(mark) ? mark : "•", task });
      continue;
    }
    const heading = body.match(HEADING);
    if (heading) {
      out.push({ kind: "text", depth, text: heading[2], heading: heading[1].length });
      continue;
    }
    const quote = body.match(QUOTE);
    out.push(quote ? { kind: "text", depth, text: quote[1], quote: true } : { kind: "text", depth, text: body });
  }
  while (out.length && out[out.length - 1].kind === "blank") out.pop();
  return out;
}

// Code spans first, so nothing inside them is read as Markdown.
const INLINE =
  /(`+)(.+?)\1|!\[\[([^\]]+)\]\]|\[\[([^\]]+)\]\]|\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|\*\*(.+?)\*\*|__(.+?)__|~~(.+?)~~|==(.+?)==|\*(?!\s)(.+?)\*|(?<![\w])_(?!\s)(.+?)_(?![\w])/g;

function linkText(inner: string): string {
  const [target, alias] = inner.split("|", 2);
  if (alias) return alias;
  const name = target.split("#")[0].split("/").pop() ?? target;
  return name.replace(/\.md$/i, "") || target.replace(/^#\^?/, "");
}

export function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const k = m.index;
    const [, , code, embed, wiki, label, url, bold, bold2, strike, mark, em, em2] = m;
    if (code !== undefined) out.push(<code key={k}>{code}</code>);
    else if (embed !== undefined) out.push(<span key={k} className="md-embed">{linkText(embed)}</span>);
    else if (wiki !== undefined) out.push(<span key={k} className="md-wikilink">{linkText(wiki)}</span>);
    else if (url !== undefined) out.push(<a key={k} href={url} target="_blank" rel="noreferrer">{inline(label)}</a>);
    else if (bold ?? bold2) out.push(<strong key={k}>{inline((bold ?? bold2)!)}</strong>);
    else if (strike !== undefined) out.push(<s key={k}>{inline(strike)}</s>);
    else if (mark !== undefined) out.push(<mark key={k}>{inline(mark)}</mark>);
    else out.push(<em key={k}>{inline((em ?? em2)!)}</em>);
    last = k + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const TASK: Record<string, string> = { x: "☑", X: "☑", " ": "☐", "-": "☒" };

export function Markdown({ source, className }: { source: string; className?: string }) {
  return (
    <div className={className ? `md ${className}` : "md"}>
      {parse(source).map((l, i) => {
        if (l.kind === "blank") return <div key={i} className="md-blank" />;
        const style = { "--depth": l.depth } as CSSProperties;
        if (l.kind === "code") {
          return (
            <pre key={i} className="md-code" style={style}>
              <code>{l.lines.join("\n")}</code>
            </pre>
          );
        }
        const cls = ["md-line", l.heading ? "md-heading" : "", l.quote ? "md-quote" : "", l.task === "x" || l.task === "X" ? "md-done" : ""]
          .filter(Boolean)
          .join(" ");
        return (
          <div key={i} className={cls} style={style}>
            {l.marker ? <span className="md-marker" aria-hidden="true">{l.marker}</span> : null}
            {l.task !== undefined ? <span className="md-task" aria-hidden="true">{TASK[l.task] ?? "☐"}</span> : null}
            <span className="md-text">{inline(l.text)}</span>
          </div>
        );
      })}
    </div>
  );
}
