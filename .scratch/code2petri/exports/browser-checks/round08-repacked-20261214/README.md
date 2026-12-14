# Round 08 fixture viewers

These viewers embed the original `1dc8d06` walkthrough graph payloads and callee maps in the uncommitted Round 08 working-tree viewer based on `d903de0`. They preserve the original fixture graph shapes, IDs, titles, and source metadata so the A–F and H–M walkthroughs use the current viewer behavior. They do not rerun source analysis, and their graphs are not newly regenerated from source. The existing [Round 08 Dots artifacts](../d903de0-working-tree-20261201/README.md) remain the G2 candidate.

The original [fixture pack](../1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/README.md) and its JSON sessions are unchanged. [manifest.json](./manifest.json) records the source HTML and output SHA-256 for each viewer. The Round 08 template SHA-256 is `7943ab44ceb9fa0c37e9f77c1dfe81c1d3ca2a3a19c189341ead4921b18cefae`; its reduction, snapshot, history, and exception engines match the hashes in the [earlier Round 08 pack](../d903de0-working-tree-20261201/README.md).

These fixture viewers have not received a full rendered browser acceptance run. Keep prior browser results attributed to their original build and report the browser/version with any new checks. For an eligible place, select it and press **Fold** in the inspector. An expanded call is inspected by clicking its background and refolded with **Fold Entire Function**.
