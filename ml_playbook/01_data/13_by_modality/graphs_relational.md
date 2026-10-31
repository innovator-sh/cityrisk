# Modality: graphs and relational structure

Many problems that look tabular are graphs: records that share keys, users and items, entities and
candidates. Recognising the graph gives the strongest features and the right constraints.

## Recognise the structure
- Bipartite: queries ↔ candidates, users ↔ items, S1 entities ↔ vendor records.
- Homogeneous: records ↔ records (duplicates), papers ↔ papers (citations).
- Constraints: one-to-one, many-to-one, transitive (if A~B and B~C then A~C), acyclic.
Count the exceptions to each candidate constraint before using it (0 exceptions in 7.6M pairs → hard rule).

## EDA
Degree distributions on both sides; connected components (size distribution; giant component?); density;
isolated nodes; how many candidates per query at each cap; overlap of candidate sets between queries.

## Features from structure
- Degree of each node (how many queries list this candidate); best score elsewhere; whether this edge is
  the node's best (reverse view).
- Shared neighbours between two nodes (co-candidates), Jaccard of neighbour sets.
- Component-level: size, density, whether the component is a clean star (one entity) or a tangle.
- Triangle consistency: agreement among a query's top candidates.
- Global: PageRank, community ids (only when the graph is dense enough to be meaningful).

## Decision-time constraints
- One-to-one / many-to-one: assign each candidate to its best query if it leads by a margin; otherwise to
  none (ambiguity → abstain). Hungarian matching only when *both* sides are one-to-one.
- Transitive closure: cluster then cut (connected components on a thresholded graph, or correlation
  clustering); measure on the metric, because closure can amplify one wrong edge into many.
- Cap per query when the metric or the audit rewards small sets.

## Models
- Start with structural features in a GBDT (usually most of the gain).
- GNNs (GraphSAGE, GAT) when neighbourhood information beyond 1–2 hops matters and data is large; need
  neighbourhood sampling to scale; validate with the same group splits.
- Link prediction: pairwise features + GBDT, or node embeddings (node2vec) + cosine.

## Validation
Split by connected component or by the scored side (queries), never by edge; edges of one node in two folds
leak. Reproduce test density (hide a share of nodes) when train and test differ.
