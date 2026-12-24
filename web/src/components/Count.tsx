import type { ReactNode } from "react";

// A number that stands out from the words around it, for a line of counts.
export const Num = ({ children }: { children: ReactNode }) => <strong className="count-number">{children}</strong>;

// "12 notes", the number standing out.
export const Count = ({ n, one, many = `${one}s` }: { n: number; one: string; many?: string }) => (
  <>
    <Num>{n}</Num> {n === 1 ? one : many}
  </>
);
