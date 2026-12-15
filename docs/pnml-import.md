# PNML import profile

The standalone viewer opens one ordinary place/transition net with the PNML
2009 `ptnet` type and the standard PNML namespace (or no XML namespace). The
net must contain at least one page. Nested and sibling pages are supported;
`referencePlace` and `referenceTransition` can point across pages or through
other references of the same kind. All declared net, page, node, reference and
arc IDs must be unique. Arcs must connect a place to a transition and may use
references as endpoints.

Names use `name/text`. Markings and arc inscriptions must be nonnegative and
positive integers respectively; absent markings default to zero and absent
inscriptions default to one. Node `graphics/position` coordinates are used
when supplied, and the viewer lays out nodes without positions. The import
starts a new session from the exported graph: a PNML file does not reconstruct
pre-export fold history. New folds can be saved and locally unfolded.

The importer rejects malformed XML, DTDs and entity declarations, multiple
nets, other net types, missing or duplicate IDs, missing, cyclic or
wrong-kind references, non-bipartite arcs, invalid markings and weights, and
non-normal arc types and unrecognized tool-specific elements. Colored, timed
and other extensions outside this profile are not supported. An invalid open leaves the current session intact.

Recognized Code2Petri net-level analysis properties are displayed as imported
analysis information. They describe the original analysis, which can be later
than the graph in a CLI export. The current session's accumulated weight and
final SM status are separate; an imported score is not completion evidence for
the current graph. The viewer preserves recognized imported analysis in saved
Fold State Snapshots. Transition Weight (`tau`) is complexity evidence, while
arc inscription weight is the firing quantity.
