// Provenance badge stub (P0). P6 adds colour by kind and a `detail` tooltip (research.md §0.2, §14).
export type BadgeKind = "FEED" | "MODEL" | "GRAPH" | "ASSUMPTION" | "SYNTHETIC";

export function Badge({ kind }: { kind: BadgeKind }) {
  return <span data-badge={kind}>{kind}</span>;
}
