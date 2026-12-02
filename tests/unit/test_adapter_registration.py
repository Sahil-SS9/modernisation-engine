"""Registration must stay fail-closed when the host declines to register a tool.

Upstream ``PluginContext.register_tool`` returns ``None`` in two situations that
both mean "the tool was NOT registered": a name already claimed by another
toolset (shadow refusal, so ``None`` is a collision), and a registration that
did not take effect.  Returning ``None`` is therefore never a successful
registration, and silently continuing would leave ``plugin.yaml`` advertising
tools the host does not actually expose.

``register_command`` (slash) is different: the host legitimately *skips* an
optional surface, for example when the name conflicts with a built-in command.
That skip must not abort plugin loading.

These tests use a purpose-built context so they need no native host.
"""

import pytest

from hermes_modernisation.adapters.hermes import register


class _Handle:
    def __init__(self, log, name):
        self._log = log
        self.name = name

    def dispose(self):
        self._log.append(self.name)


class _Ctx:
    """Minimal stand-in for the host PluginContext."""

    def __init__(self, refuse_tool=None, slash_skipped=False):
        self.refuse_tool = refuse_tool
        self.slash_skipped = slash_skipped
        self.registered_tools = []
        self.handles = []
        self.disposed = []

    def register_cli_command(self, name, description, setup_fn, handler_fn=None, **kwargs):
        handle = _Handle(self.disposed, "cli:" + name)
        self.handles.append(handle)
        return handle

    def register_command(self, name, handler, **kwargs):
        if self.slash_skipped:
            return None
        handle = _Handle(self.disposed, "slash:" + name)
        self.handles.append(handle)
        return handle

    def register_tool(self, name, toolset, schema, handler, **kwargs):
        if name == self.refuse_tool:
            return None
        self.registered_tools.append(name)
        handle = _Handle(self.disposed, "tool:" + name)
        self.handles.append(handle)
        return handle


def test_registration_refuses_when_the_host_declines_a_tool():
    ctx = _Ctx(refuse_tool="modernise_run")
    with pytest.raises(RuntimeError, match="collision"):
        register(ctx)
    # Fail-closed: every handle created before the refusal is released.
    assert sorted(ctx.disposed) == sorted(handle.name for handle in ctx.handles)
    assert "modernise_run" not in ctx.registered_tools


def test_registration_tolerates_a_skipped_optional_slash_surface():
    ctx = _Ctx(slash_skipped=True)
    register(ctx)
    assert ctx.registered_tools, "tools must still register when slash is skipped"
    assert ctx.disposed == []


def test_registration_records_every_tool_when_the_host_accepts_them():
    ctx = _Ctx()
    register(ctx)
    assert ctx.registered_tools
    assert ctx.disposed == []
