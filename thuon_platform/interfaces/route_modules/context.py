# interfaces/route_modules/context.py
"""Shared app context for blueprint route modules.

create_app() populates this namespace with the factory-level helpers
(build_instance, execute_tool, chat_events, pipeline runner factory,
record_run, services) before registering the ctx-dependent
blueprints. Route modules import `ctx` and call ctx.<helper>(...);
the helpers themselves stay in web_app.py as factory wiring.
"""

from types import SimpleNamespace

ctx = SimpleNamespace()
