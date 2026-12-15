// ▾ for open, ▸ for closed, on a button that hides or shows what is below it.
export function Chevron({ closed }: { closed: boolean }) {
  return (
    <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" className={closed ? "chevron closed" : "chevron"}>
      <path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
