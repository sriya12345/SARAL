"""Turn a mapping into a flowchart: paper steps in order (flow edges), each
linked to the code that implements it (implements edges). Also exports Mermaid
so the chart can be pasted into a README or GitHub issue."""
import re


def generate_flowchart(steps, mappings, symbols):
    nodes, edges = [], []
    for order, step in enumerate(steps):
        nodes.append(
            {"id": step["id"], "type": "step", "order": order, "label": step["name"],
             "description": step["description"], "section": step["section"]}
        )
        if order:
            edges.append({"source": steps[order - 1]["id"], "target": step["id"], "type": "flow"})
    for sid, sym in symbols.items():
        nodes.append(
            {"id": sid, "type": "code", "label": sym["qualname"], "file": sym["file"],
             "line": sym["line"], "end_line": sym["end_line"], "kind": sym["kind"]}
        )
    for step_id, matches in mappings.items():
        for m in matches:
            edges.append(
                {"source": step_id, "target": m["symbol_id"], "type": "implements",
                 "confidence": m["confidence"], "reason": m["reason"]}
            )
    return {"nodes": nodes, "edges": edges}


def _label(text: str) -> str:
    return re.sub(r'["\[\]{}<>|]', " ", text).strip()[:60]


def to_mermaid(steps, mappings, symbols) -> str:
    lines = ["flowchart LR", "  subgraph Paper"]
    lines += [f'    {s["id"]}["{_label(s["name"])}"]' for s in steps]
    lines += [f'    {a["id"]} --> {b["id"]}' for a, b in zip(steps, steps[1:])]
    lines += ["  end", "  subgraph Code"]
    lines += [f'    {sid}["{_label(sym["qualname"])}<br/>{_label(sym["file"])}:{sym["line"]}"]' for sid, sym in symbols.items()]
    lines.append("  end")
    arrow = {"high": "==>", "medium": "-->", "low": "-.->"}
    for step_id, matches in mappings.items():
        lines += [f'  {step_id} {arrow[m["confidence"]]} {m["symbol_id"]}' for m in matches]
    return "\n".join(lines)
