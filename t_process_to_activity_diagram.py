
import os
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple

def localname(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag

def flatten_config(elem: ET.Element, prefix: str = "") -> List[Tuple[str, str]]:
    items = []
    txt = (elem.text or "").strip()
    if txt:
        items.append((prefix.rstrip("/"), txt))
    for child in list(elem):
        key = localname(child.tag)
        child_prefix = f"{prefix}{key}/"
        items.extend(flatten_config(child, child_prefix))
    return items

def parse_process_xml(path: str) -> Dict:
    tree = ET.parse(path)
    root = tree.getroot()

    proc_name_node = root.find(".//{*}name")
    process_name = proc_name_node.text.strip() if proc_name_node is not None else os.path.basename(path)

    start_name_node = root.find(".//{*}startName")
    end_name_node = root.find(".//{*}endName")
    start_label = start_name_node.text.strip() if start_name_node is not None else "Start"
    end_label = end_name_node.text.strip() if end_name_node is not None else "End"

    # Look for <pd:starter>
    starter_node = root.find(".//{*}starter")
    starter = None
    if starter_node is not None:
        starter = {
            "name": starter_node.get("name", "Starter"),
            "type": (starter_node.findtext("./{*}type") or "").strip(),
            "resourceType": (starter_node.findtext("./{*}resourceType") or "").strip(),
            "config": flatten_config(starter_node.find("./{*}config")) if starter_node.find("./{*}config") is not None else [],
            "inputBindings": flatten_config(starter_node.find("./{*}inputBindings")) if starter_node.find("./{*}inputBindings") is not None else [],
        }

    activities = []
    for a in root.iter():
        if localname(a.tag).lower() == "activity":
            name = a.get("name", "").strip() or f"Activity_{len(activities)+1}"
            type_node = a.find("./{*}type")
            resource_node = a.find("./{*}resourceType")
            config_node = a.find("./{*}config")
            input_bindings = a.find("./{*}inputBindings")
            x_node, y_node = a.find("./{*}x"), a.find("./{*}y")

            act = {
                "name": name,
                "type": (type_node.text.strip() if type_node is not None and type_node.text else ""),
                "resourceType": (resource_node.text.strip() if resource_node is not None and resource_node.text else ""),
                "x": (x_node.text.strip() if x_node is not None and x_node.text else ""),
                "y": (y_node.text.strip() if y_node is not None and y_node.text else ""),
                "config": flatten_config(config_node) if config_node is not None else [],
                "inputBindings": flatten_config(input_bindings) if input_bindings is not None else [],
            }
            activities.append(act)

    transitions = []
    for t in root.iter():
        if "transition" in localname(t.tag).lower():
            frm_node = t.find(".//{*}from")
            to_node = t.find(".//{*}to")
            cond_type = t.find(".//{*}conditionType")
            cond_text = t.find(".//{*}condition")
            label = ""
            if cond_type is not None and (cond_type.text or "").strip():
                c = cond_type.text.strip()
                if c.lower() != "always":
                    label = c
            if not label and cond_text is not None and (cond_text.text or "").strip():
                label = cond_text.text.strip()
            transitions.append({
                "from": (frm_node.text.strip() if frm_node is not None and frm_node.text else ""),
                "to": (to_node.text.strip() if to_node is not None and to_node.text else ""),
                "label": label
            })

    return {
        "process_name": process_name,
        "starter": starter,
        "start_label": start_label,
        "end_label": end_label,
        "activities": activities,
        "transitions": transitions
    }

def sanitize_id(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not re.match(r"[A-Za-z_]", base):
        base = f"n_{base}"
    return base

def to_beta_plantuml(model: Dict, vertical: bool = True) -> str:
    lines = []
    lines.append("@startuml")
    if vertical:
        lines.append("!pragma useVerticalIf on")
    lines.append(f"title {model['process_name']}")
    lines.append("start")

    # Emit starter if present
    starter = model.get("starter")
    if starter:
        label = starter["name"]
        lines.append(f":{label};")
        note_lines = ["Starter"]
        if starter.get("type"):
            note_lines.append(f"Type: {starter['type']}")
        if starter.get("resourceType"):
            note_lines.append(f"Resource: {starter['resourceType']}")
        if starter.get("config"):
            note_lines.append("Config:")
            for k, v in starter["config"]:
                note_lines.append(f"  - {k}: {v}")
            # if len(starter["config"]) > 8:
            #     note_lines.append(f"  ... (+{len(starter['config'])-8} more)")
        if starter.get("inputBindings"):
            note_lines.append("Input Bindings:")
            for k, v in starter["inputBindings"][:5]:
                note_lines.append(f"  - {k}: {v}")
            if len(starter["inputBindings"]) > 5:
                note_lines.append(f"  ... (+{len(starter['inputBindings'])-5} more)")
        lines.append("note right")
        lines.extend(note_lines)
        lines.append("end note")


    # Map activities for lookup
    activities = {a["name"]: a for a in model["activities"]}

    transitions_by_from = {}
    for tr in model["transitions"]:
        transitions_by_from.setdefault(tr["from"], []).append(tr)

    def emit_action(act_name: str):
        """Emit activity as an action with optional note"""
        label = act_name.replace('"', '\\"')
        lines.append(f":{label};")
        if act_name in activities:
            act = activities[act_name]
            note_lines = []
            if act.get("type"):
                note_lines.append(f"Type: {act['type']}")
            if act.get("resourceType"):
                note_lines.append(f"Resource: {act['resourceType']}")
            if act.get("x") or act.get("y"):
                note_lines.append(f"Position: ({act.get('x') or '?'} , {act.get('y') or '?'})")
            if act.get("config"):
                note_lines.append("Config:")
                for k, v in act["config"][:8]:
                    note_lines.append(f"  - {k}: {v}")
                if len(act["config"]) > 8:
                    note_lines.append(f"  ... (+{len(act['config'])-8} more)")
            if act.get("inputBindings"):
                note_lines.append("Input Bindings:")
                for k, v in act["inputBindings"][:5]:
                    note_lines.append(f"  - {k}: {v}")
                if len(act["inputBindings"]) > 5:
                    note_lines.append(f"  ... (+{len(act['inputBindings'])-5} more)")
            if note_lines:
                lines.append("note right")
                lines.extend(note_lines)
                lines.append("end note")

    def emit_branch(src: str, visited=None):
        if visited is None:
            visited = set()
        if src in visited:
            return
        visited.add(src)

        trs = transitions_by_from.get(src, [])
        if not trs:
            lines.append("stop")
            return

        if len(trs) > 1:
            for idx, tr in enumerate(trs):
                cond = tr["label"] or f"cond_{idx+1}"
                dst = tr["to"]
                if idx == 0:
                    lines.append(f"if ({cond}) then (yes)")
                elif idx < len(trs) - 1:
                    lines.append(f"elseif ({cond}) then (yes)")
                else:
                    lines.append(f"else (no)")
                emit_action(dst)
                emit_branch(dst, visited)
            lines.append("endif")
        else:
            dst = trs[0]["to"]
            emit_action(dst)
            emit_branch(dst, visited)

    # For traversal, prefer starter as the root
    root_node = starter["name"] or model["start_label"]
    emit_branch(root_node)

    lines.append("stop")
    lines.append("@enduml")
    return "\n".join(lines)

def generate_for_file(path: str, out_dir: str = ".", beta: bool = False) -> str:
    model = parse_process_xml(path)
    if beta:
        puml = to_beta_plantuml(model)
    else:
        # fallback to beta if no other mode required
        puml = to_beta_plantuml(model)
    out_name = os.path.splitext(os.path.basename(path))[0] + ".puml"
    out_path = os.path.join(out_dir, out_name)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(puml)
    return out_path

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Convert TIBCO .process XML to PlantUML activity diagram (beta syntax)")
    parser.add_argument("inputs", nargs="+", help="Input .process files")
    parser.add_argument("-o", "--outdir", default=".", help="Output directory for .puml files")
    parser.add_argument("--beta", action="store_true", help="Generate PlantUML using beta activity diagram syntax")
    args = parser.parse_args()

    for inp in args.inputs:
        if os.path.exists(inp):
            out_file = generate_for_file(inp, args.outdir, args.beta)
            print(f"Generated {out_file}")
        else:
            print(f"File not found: {inp}")
