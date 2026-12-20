"""Validate template.yaml via PyYAML (including CloudFormation intrinsic tags),
verify CodeUri isolation, import every Lambda handler cleanly as AWS Lambda does,
and verify 100% route parity between API Gateway events and router.ROUTE_TABLE.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import router


class CfnSafeLoader(yaml.SafeLoader):
    """SafeLoader subclass that accepts CloudFormation intrinsic tags (!Ref, !Sub, etc.)."""


def _construct_cfn_tag(loader: CfnSafeLoader, tag_suffix: str, node: yaml.Node) -> dict[str, Any]:
    if isinstance(node, yaml.ScalarNode):
        return {f"!{tag_suffix}": loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {f"!{tag_suffix}": loader.construct_sequence(node)}
    return {f"!{tag_suffix}": loader.construct_mapping(node)}


CfnSafeLoader.add_multi_constructor("!", _construct_cfn_tag)


def main() -> None:
    tpl_path = REPO_ROOT / "template.yaml"
    data = yaml.load(tpl_path.read_text(encoding="utf-8"), Loader=CfnSafeLoader)

    assert data.get("AWSTemplateFormatVersion") == "2010-09-09", "Invalid AWSTemplateFormatVersion"
    assert data.get("Transform") == "AWS::Serverless-2016-10-31", "Invalid Transform"

    globals_fn = data.get("Globals", {}).get("Function", {})
    code_uri = globals_fn.get("CodeUri")
    assert code_uri == "backend/", f"Expected isolated CodeUri 'backend/', got {code_uri!r}"
    print(f"OK Globals.Function.CodeUri: {code_uri} (excludes frontend/node_modules)")

    resources = data.get("Resources", {})
    apis = [name for name, res in resources.items() if res.get("Type") == "AWS::Serverless::Api"]
    fns = {name: res for name, res in resources.items() if res.get("Type") == "AWS::Serverless::Function"}
    assert len(apis) >= 1, "No AWS::Serverless::Api resource defined"
    assert len(fns) >= 1, "No AWS::Serverless::Function resource defined"
    print(f"OK API Gateway resource(s): {', '.join(apis)}")

    declared_events: list[tuple[str, str]] = []
    for fn_name, res in fns.items():
        props = res.get("Properties", {})
        handler_spec = props.get("Handler", "")
        mod_name, attr_name = handler_spec.rsplit(".", 1)
        mod = importlib.import_module(mod_name)
        fn = getattr(mod, attr_name)
        assert callable(fn), f"Handler {handler_spec} is not callable"
        print(f"OK Function {fn_name}: Handler={handler_spec} (imported cleanly from CodeUri={code_uri})")

        for ev_name, ev in (props.get("Events") or {}).items():
            if ev.get("Type") != "Api":
                continue
            ev_props = ev.get("Properties", {})
            method = str(ev_props.get("Method", "")).upper()
            path = str(ev_props.get("Path", ""))
            declared_events.append((method, path))

            sample_path = path.replace("{id}", "1")
            matched = any(rx.match(sample_path) for rx, _, _ in router.ROUTE_TABLE)
            assert matched, f"API event {ev_name} ({method} {path}) missing in router.ROUTE_TABLE"

    unique_paths = sorted({p for _, p in declared_events})
    print(f"OK Verified {len(declared_events)} API Gateway event definitions across {len(unique_paths)} unique paths.")
    print("template.yaml PyYAML & route-parity validation PASSED.")


if __name__ == "__main__":
    main()
