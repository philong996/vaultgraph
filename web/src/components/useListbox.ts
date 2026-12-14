import { type KeyboardEvent, useEffect, useId, useState } from "react";

export function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

// A search box's list of results, for a combobox input: ↑/↓ to move, Enter to pick,
// Esc to close; the list closes when the input loses focus. Shared by the go-to-note
// box and the Hierarchy's search, so both behave the same.
export function useListbox<T>(items: T[], onPick: (item: T) => void) {
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const listId = useId();
  const shown = open && items.length > 0;

  const inputProps = {
    role: "combobox" as const,
    "aria-expanded": shown,
    "aria-controls": listId,
    "aria-autocomplete": "list" as const,
    "aria-activedescendant": shown && items[active] ? `${listId}-${active}` : undefined,
    onFocus: () => setOpen(true),
    onBlur: () => setTimeout(() => setOpen(false), 150),
    onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setOpen(true);
        setActive((a) => Math.min(a + 1, items.length - 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActive((a) => Math.max(a - 1, 0));
      } else if (e.key === "Enter" && open && items[active]) {
        e.preventDefault();
        onPick(items[active]);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    },
  };

  const optionProps = (i: number) => ({
    id: `${listId}-${i}`,
    role: "option" as const,
    "aria-selected": i === active,
    className: i === active ? "active" : undefined,
    onMouseDown: (e: React.MouseEvent) => {
      e.preventDefault();
      onPick(items[i]);
    },
    onMouseEnter: () => setActive(i),
  });

  // After the text changes: back to the first result, and open.
  const reset = () => {
    setActive(0);
    setOpen(true);
  };

  return { open, setOpen, listId, inputProps, optionProps, reset };
}
