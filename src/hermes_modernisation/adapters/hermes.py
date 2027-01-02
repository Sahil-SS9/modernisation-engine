"""Thin Hermes Python plugin SDK adapter; all surfaces call the same host-neutral service."""

import argparse
import json
import shlex
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from hermes_sdk import CliArgument, CliContext, CliResult, CommandContext, Plugin, Services, ToolCall, ToolParams
from pydantic import ConfigDict, Field, create_model

from ..errors import result as error_result
from ..interface import OPERATIONS as OPERATIONS
from ..interface import PROPERTIES, REQUIRED, arguments_for, setup
from ..jsonio import ContractError
from ..service import Engine

DESCRIPTIONS = {
    "schema": "Read the versioned MigrationJob header definition and SHA-256. No private job/expected values, filesystem writes, approvals, programs or model calls. Referenced execution/review evidence is validated separately.",
    "recover_build": "With a fresh exact signed owner decision and no active builder, quarantine the reserved candidate without deletion/reuse, retain failed files and require a new migration review and fresh candidate namespace. No program/model execution.",
    "control_request": "Prepare an unsigned exact owner cancel/recovery decision for a stored attempt. No Docker access, permission or program replay.",
    "cancel": "Persist a separately signed owner cooperative-stop request. Never steals the live worker runtime lock; uncertain/lost work needs explicit recovery.",
    "recover": "With a fresh exact signed owner control grant and no live runtime owner, retire only the stored attempt container, verify absence and fence old workers. Never replays code or adopts partial evidence; fresh execution needs a new attempt/grant.",
    "review_request": "Prepare an unsigned exact owner review decision for the current private contract/proposal. Does not approve or execute anything.",
    "review": "Accept only an authentic externally signed exact owner review against trusted enrolled public keys. Review does not permit process execution; caller text is never authority.",
    "proposal": "Register a bounded literal source proposal after a protected baseline. No execution or approval; paths and source preimages are checked.",
    "build": "Materialise the separately owner-reviewed proposal at an engine-reserved candidate path. No programs, installs or models run; source stays unchanged.",
    "run": "Execute one exact stored attempt only with current trusted configuration, signed one-use operation authority and protected review prerequisites. Network off, fixed rootless limits, no implicit retry or merge.",
    "resume": "Revalidate an already completed stored execution only. Pending, interrupted or uncertain execution requires explicit recovery; never blindly replays programs.",
    "response_protocol": "Describe input-only JSON process requests and actual JSON responses. No expected values, execution, model calls or proof are produced by this descriptor.",
    "prepare": "Persist an UNSIGNED exact execution request. No permission, process, model or automatic replay. An actor label is not approval.",
    "attempts": "Read private job attempt metadata, without worker capabilities, execution or writes.",
    "contract": (
        "Register an unreviewed protected JSON-response contract and exact source citations. "
        "Expected values stay in private job storage, outside candidate mounts. "
        "This stores data only, grants no authority and runs no app or model."
    ),
    "record": (
        "Record operator-evaluated retained run output for a job after trusted "
        "per-case evaluation. Never runs repository code or models. Recorded "
        "data is candidate-authored JUnit evidence, never authenticated proof."
    ),
    "protocol": (
        "Read-only descriptor of the owned junit-stdout-v1 producer program "
        "(bytes plus SHA-256). Runs nothing by itself."
    ),
    "recipe": (
        "Apply the fixed reviewed metadata recipe (NO AI, no dependency "
        "resolution, no installation) to produce a disposable candidate root. "
        "Text metadata files get a per-file unified diff; the uv.lock lane "
        "replays owner-reviewed, hash-pinned candidate bytes, with provenance "
        "plus a package-level delta as the declared lock review surface "
        "instead of a line-level diff. Original source is never modified."
    ),
}


plugin = Plugin()


def _invoke(services: Services, action: str, arguments: dict) -> dict:
    try:
        # The serving profile's data folder and settings, resolved on EVERY call, never at import.
        data = Path(services.data_dir)
        data.mkdir(parents=True, exist_ok=True)
        operator_config = services.settings.get("operator_config", None)
        return Engine(data / "private", operator_config=operator_config).invoke(action, arguments)
    except (ContractError, OSError, ValueError, PermissionError) as error:
        return error_result(error, action)


class _Inputs(ToolParams, extra="allow"):
    """The model's arguments as sent: the engine validates them, unknown ones included."""


def _declare(action: str) -> None:
    required = REQUIRED[action]
    fields = required if action != "status" else ["job"]
    schema = ConfigDict(json_schema_extra={"required": required, "additionalProperties": False})
    base = type(f"_{action}_base", (_Inputs,), {"model_config": schema, "__module__": __name__})
    inputs = create_model(f"_{action}_inputs", __base__=base, **{
        key: (Any, Field(default_factory=lambda: None, json_schema_extra=dict(PROPERTIES[key])))
        for key in fields
    })

    def call(ctx: ToolCall, params: ToolParams) -> str:
        return json.dumps(_invoke(ctx.services, action, params.model_dump(exclude_unset=True)))

    call.__name__ = "modernise_" + action
    call.__doc__ = DESCRIPTIONS.get(
        action,
        "Source-read-only " + action + ". Writes only plugin-owned job metadata. Never runs repository code or models.",
    )
    call.__annotations__ = {"ctx": ToolCall, "params": inputs, "return": str}
    plugin.tool(call, toolset="modernisation-engine")


for _action in REQUIRED:
    _declare(_action)


def _cli_arguments() -> Iterator[CliArgument]:
    """``hermes modernise`` declared from ``interface.setup``, which the slash and standalone parsers use."""
    parser = argparse.ArgumentParser(add_help=False)
    setup(parser)
    for action in parser._actions:
        yield CliArgument(
            action.option_strings[0] if action.option_strings else action.dest,
            kind=action.type or str,
            choices=tuple(action.choices or ()),
            default=action.default,
            optional=action.nargs == "?",
        )


@plugin.cli_command("modernise", "Migration source assessment and evidence status", arguments=tuple(_cli_arguments()))
def _cli(ctx: CliContext, args: Mapping[str, Any]) -> CliResult:
    fields = {key: args.get(key) for key in PROPERTIES}
    try:
        result = _invoke(ctx.services, args["operation"], arguments_for(fields))
    except ContractError as error:
        result = {"error": "INVALID_ARGUMENTS", "message": str(error), "execution_performed": False}
    return CliResult(json.dumps(result), 2 if "error" in result else 0)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ContractError(message)


@plugin.command(
    "modernise",
    "Assess sources, plan review and inspect evidence; execution gated",
    args_hint="<operation> [options]",
    argument_mode="text",
)
def _slash(ctx: CommandContext, raw_args: str) -> str:
    try:
        words = shlex.split(raw_args or "status")
        configured = ctx.services.settings.get("operator_config", None)
        if words and (words[0] == "approve" or (words[0] in ("run", "resume") and configured is None)):
            return json.dumps(_invoke(ctx.services, words[0], {}))
        parser = _Parser(add_help=False)
        setup(parser)
        arguments = parser.parse_args(words)
        fields = {key: getattr(arguments, key, None) for key in PROPERTIES}
        return json.dumps(_invoke(ctx.services, arguments.operation, arguments_for(fields)))
    except (ContractError, ValueError) as error:
        return json.dumps({"error": "INVALID_ARGUMENTS", "message": str(error)})
