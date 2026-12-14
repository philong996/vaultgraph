// A hierarchy relation, in its colour (belong-to, instance-of, contribute-to); others in grey.
export function RelationTag({ relation }: { relation: string }) {
  return <span className={`rel-tag rel-${relation}`}>{relation}</span>;
}
