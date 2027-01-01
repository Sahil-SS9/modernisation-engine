"""Native directory-plugin entrypoint: the SDK declarations from the plugin's own copy of the domain package,
imported relatively so no installed copy can stand in for it."""

from hermes_sdk import Plugin

from .src.hermes_modernisation.adapters.hermes import plugin as _declared

plugin = Plugin()
plugin.include(_declared)
