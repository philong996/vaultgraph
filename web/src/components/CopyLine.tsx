import { useState } from "react";

// A button that copies `text`, and says so for a moment.
export function CopyButton({ text, label = "Copy", title }: { text: string; label?: string; title?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="link-button"
      title={title}
      aria-label={title ?? label}
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
    >
      {copied ? "Copied" : label}
    </button>
  );
}

// A line to paste into a note, with a Copy button.
export function CopyLine({ text }: { text: string }) {
  return (
    <span className="copy-line">
      <code>{text}</code>
      <CopyButton text={text} />
    </span>
  );
}
