import { useSearchParams } from "react-router";

// A checkbox kept in the URL, e.g. "show empty" on Orphans.
export function useFlag(name: string): [boolean, (on: boolean) => void] {
  const [params, setParams] = useSearchParams();
  const on = params.get(name) === "1";
  const set = (v: boolean) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (v) next.set(name, "1");
        else next.delete(name);
        return next;
      },
      { replace: true },
    );
  return [on, set];
}

export function Toggle({ label, on, onChange }: { label: string; on: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="toggle">
      <input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}
