"""The SDK declarations: the surface the manifest advertises, and each surface reaching the shared service.

Hermes owns registration for SDK plugins: a name it declines (already taken by another toolset) is logged and
left out by the host, so the adapter no longer refuses the whole plugin itself. The names are prefixed
``modernise_`` and the catalog gate checks them against built-in tools.
"""

import json
from pathlib import Path
from types import SimpleNamespace

from hermes_modernisation.adapters import hermes as adapter
from hermes_sdk.testing import FakeServices, TestHost

_MANIFEST = Path(__file__).resolve().parents[2] / "plugin.yaml"


def _manifest_tools() -> list[str]:
    lines = _MANIFEST.read_text().splitlines()
    names = []
    for line in lines[lines.index("provides_tools:") + 1 :]:
        if not line.startswith("  - "):
            break
        names.append(line[4:].strip())
    return names


def test_every_manifest_tool_and_both_commands_are_declared():
    assert sorted(tool.name for tool in adapter.plugin.tools) == sorted(_manifest_tools())
    declared = sorted((type(item).__name__, item.name) for item in adapter.plugin.extensions)
    assert declared == [("CliCommand", "modernise"), ("SlashCommand", "modernise")]


def test_the_model_sees_the_declared_schema():
    (inventory,) = [tool for tool in adapter.plugin.tools if tool.name == "modernise_inventory"]
    parameters = inventory.schema["parameters"]
    assert parameters["required"] == ["job", "section", "page"]
    assert parameters["additionalProperties"] is False
    assert parameters["properties"]["page"]["type"] == "integer"


def test_tools_cli_and_slash_reach_the_same_service():
    with TestHost(adapter.plugin, services=FakeServices()) as host:
        tool = json.loads(host.call_tool("modernise_schema", {"name": "business-rule-v1"}))
        cli = host.run_command("modernise", ["schema", "--name", "business-rule-v1"])
        slash = adapter._slash(SimpleNamespace(services=host.services), "schema --name business-rule-v1")
    assert tool["schema"]["properties"]["kind"]["const"] == "BusinessRule"
    assert (cli.status, json.loads(cli.text)) == (0, tool)
    assert json.loads(slash) == tool


def test_cli_errors_exit_2():
    with TestHost(adapter.plugin, services=FakeServices()) as host:
        result = host.run_command("modernise", ["inventory", "--job", "nope", "--section", "rules", "--page", "0"])
    assert result.status == 2
    assert "error" in json.loads(result.text)
