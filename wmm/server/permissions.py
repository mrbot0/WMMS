"""Which permission every API route needs when accounts are on (2.9). Keyed by the name of the Handler method, so a new
route cannot slip through: a write that is not listed here needs the permissions of an administrator (users.manage and
roles.manage), a read that is not listed only a signed-in user. Runs of tools are also checked one by one against the
area and risk of each tool (accounts.can_run)."""
from __future__ import annotations

from typing import Callable, Dict, List, Sequence, Union

# Reachable without a session: what the sign-in screen needs.
PUBLIC = {"info", "proof", "pair", "changelog", "auth_state", "auth_login", "auth_setup", "language_choose"}
# Reachable with a limited session (password to change, two-step to set up).
LIMITED_OK = {"info", "proof", "changelog", "auth_state", "auth_me", "auth_logout", "auth_password", "auth_2fa_begin", "auth_2fa_confirm", "token_check", "actions_list_noop"}
# 2.23: what is about people (who uses the PC and when, which program used the webcam): with accounts
# off these need the key of the console, like a change does, because every program and every user of this PC reaches the port.
PERSONAL = {"usage_get", "usage_history", "privacy_uses"}
ADMIN = ("users.manage", "roles.manage")

# 2.19: undoing a manual change is that change made again the other way round, so it needs the same permission besides
# history.undo. Tools of the catalog need the right to run them; an action not listed here needs an administrator.
UNDO_ALSO = {"integrity.registry": "registry.edit", "services.audit": "services.control", "services.control": "services.control",
             "performance.process_priority": "processes.control", "performance.end_process": "processes.control", "performance.start_process": "processes.control",
             "agent.update": "agent.control", "performance.profile": "run.performance.safe",
             "network.block": "run.network.moderate", "network.doh": "run.network.moderate", "network.wake": "run.network.moderate",
             "security.app_permission": "run.security.moderate", "security.quarantine": "run.security.moderate", "updates.pause": "run.updates.moderate", "apps.pc_move": "apps.manage",
             "printers.default": "run.services.moderate", "printers.remove": "run.services.high"}

Rule = Union[str, Sequence[str], Callable[[tuple], Union[str, Sequence[str]]]]


def _area(gruppi: tuple) -> str:
    return f"view.{gruppi[0]}" if gruppi else "view.dashboard"


def _script(gruppi: tuple) -> str:
    return "scripts.run" if gruppi and gruppi[-1] == "run" else "scripts.manage"


RULES: Dict[str, Rule] = {
    # pages: what a role sees
    "dashboard": "view.dashboard", "recommendations": "view.recommendations", "area": _area,
    "area_saved": "view.reports",  # and the area must be one the role may know about (Handler._see_area)
    "event_list": "view.events", "event_meta": "view.events",
    "hardware_inventory": "view.hardware", "hardware_sensors": "view.hardware", "trends_get": "view.hardware", "trends_post": "view.hardware",
    "hardware_monitor_tool": "view.hardware",
    "process_list": "view.processes", "service_list": "view.processes", "services_audit_get": "view.processes",
    "processes_audit_get": "view.processes", "processes_audit_end_post": "processes.control", "boost_get": "view.dashboard",
    "registry_key": "view.registry", "registry_search": "view.registry", "registry_export": ("view.registry", "export.data"), "registry_backups": "view.registry",
    "script_list": "view.scripts", "script_get": "view.scripts",
    "history": "view.history", "run_log": "view.history", "export": "export.data",
    "get_settings": (), "get_autostart": "view.settings",  # report branding: read by the dashboard and reports
    "protection_status": "view.settings", "notification_get": "view.settings",
    "digest_get": "view.settings", "update_check": "view.settings", "update_status": "view.settings", "app_settings_get": "view.settings", "notify_log_get": "view.settings",
    "list_schedules": "view.schedules", "list_routines": "view.schedules",
    "crashes_get": "view.integrity", "early_warning_get": "view.integrity", "boot_get": "view.startup",
    "goodconfig_get": "view.security", "goodconfig_plan_post": "view.security", "suspicious_get": "view.security", "suspicious_post": "view.security",
    "drift_get": "view.security", "drift_post": "view.security", "restore_list": "view.security", "restore_open": "view.security",
    "phone_get": "view.fleet", "fleet_get": "view.fleet", "fleet_batch_get": "view.fleet", "fleet_run_get": "view.fleet",
    "custom_tools_get": "view.toolbox", "symptoms_get": "view.toolbox", "diagnose_post": "view.toolbox",
    "connection_get": "view.netscan", "connection_post": "view.netscan", "kev_get": "view.netscan", "kev_post": "view.netscan",
    "wifi_history_get": "view.netscan", "upnp_get": "view.netscan", "scan_interfaces_get": "view.netscan", "radio_get": "view.netscan",
    "network_devices": "view.netscan",
    "app_list": "view.apps", "app_updates": "view.apps", "app_rules": "view.apps", "uninstall_status": "view.apps",
    # things a role may do
    "elevate": "agent.control", "stop_all": "agent.control", "protect": "agent.control", "update_install": "agent.control", "update_back": "agent.control", "put_autostart": "agent.control",
    "process_operation": "processes.control", "process_start": "processes.control", "service_control": "services.control",
    "services_audit_apply_post": "services.control",  # changes start types, but only those the analysis proposes
    "script_create": "scripts.manage", "script_operation": _script, "timer_start": "scripts.run", "timer_cancel": "scripts.run",
    "registry_change": "registry.edit", "scan_all": "scan.run", "scan_area": "scan.run",
    "start_run": (), "start_safe": (),  # checked tool by tool
    "prune_history": "history.prune", "run_undo_post": "history.undo",
    "put_settings": "settings.edit", "toggle_startup": "startup.toggle",
    "create_schedule": "schedules.manage", "update_schedule": "schedules.manage", "delete_schedule": "schedules.manage",
    "resync_schedule": "schedules.manage", "test_schedule": "schedules.manage",
    "goodconfig_apply_post": "goodconfig.apply", "goodconfig_revert_post": "goodconfig.apply",
    "suspicious_settings_put": "settings.edit", "digest_put": "notifications.manage", "digest_send_post": "notifications.manage",
    "assistant_get": "assistant.use", "assistant_chat_post": "assistant.use", "assistant_chat_get": "assistant.use",
    "assistant_key_put": "settings.edit", "assistant_install_post": "settings.edit",
    "phone_put": "phone.manage", "phone_pair_post": "phone.manage", "phone_firewall_post": "phone.manage", "phone_remove_delete": "phone.manage",
    "fleet_batch_post": "fleet.run", "fleet_run_post": "fleet.run",
    "fleet_share_put": "fleet.manage", "fleet_key_post": "fleet.manage", "fleet_firewall_post": "fleet.manage", "fleet_add_post": "fleet.manage",
    "fleet_remove_delete": "fleet.manage",
    "custom_tools_post": "custom_tools.manage", "custom_tool_put": "custom_tools.manage", "custom_tool_delete": "custom_tools.manage",
    "bluetooth_ignore_post": "network.scan", "upnp_scan_post": "network.scan", "radio_scan_post": "network.scan", "network_scan": "network.scan",
    "notification_put": "notifications.manage", "notification_test": "notifications.manage",
    "update_app_rules": "apps.manage", "app_update": "apps.manage", "app_operation": "apps.manage", "clean_leftovers": "apps.manage",
    "store_remove": "apps.manage", "browser_clean": "apps.manage",
    # 2.9: accounts
    "auth_me": (), "auth_logout": (), "auth_password": (), "auth_profile": (), "auth_2fa_begin": (), "auth_2fa_confirm": (), "auth_2fa_disable": (),
    "auth_sessions": (), "auth_signout_others": (), "auth_disable": ADMIN, "token_check": (),
    "users_get": "users.view", "user_get": "users.view", "user_activity": ("users.view", "audit.view"), "users_export": ("users.view", "export.data"),
    "users_overview": "users.view", "sessions_get": "users.view", "roles_get": "users.view", "role_get": "users.view", "roles_compare": "users.view",
    "role_export": "users.view", "permissions_get": "users.view", "role_templates": "users.view",
    "user_create": "users.manage", "user_update": "users.manage", "user_delete": "users.manage", "user_copy": "users.manage",
    "user_reset_password": "users.manage", "user_unlock": "users.manage", "user_reset_2fa": "users.manage", "users_bulk": "users.manage",
    "users_import": "users.manage", "user_signout": "sessions.manage", "session_revoke": "sessions.manage",
    "role_create": "roles.manage", "role_update": "roles.manage", "role_delete": "roles.manage", "role_copy": "roles.manage", "role_reset": "roles.manage",
    "role_import": "roles.manage",
    "policy_get": "users.view", "policy_put": "settings.security",
    "audit_get": "audit.view", "audit_export": ("audit.view", "export.data"), "audit_prune": "settings.security",
    # 2.9: settings
    "app_settings_put": "settings.edit", "app_settings_reset": "settings.edit", "config_export": "data.backup", "config_import": "data.backup",
    "db_maintenance": "settings.edit", "db_info": "view.settings", "agent_log": "view.settings",
    "notify_test_channel": "notifications.manage", "telegram_detect": "notifications.manage", "telegram_bot": "notifications.manage",
    "webhook_test": "notifications.manage", "notify_log_clear": "notifications.manage", "smtp_presets": "view.settings",
    "retention_run": "settings.edit",
    "openapi_get": (),  # 2.11: any signed-in user or token
}


def required(nome: str, metodo: str, gruppi: tuple) -> List[str]:
    """The permissions a request needs: [] for any signed-in user."""
    if nome in RULES:
        regola = RULES[nome]
        if callable(regola):
            regola = regola(gruppi)
        return [regola] if isinstance(regola, str) else list(regola)
    return [] if metodo in ("GET", "HEAD") else list(ADMIN)


# 2.10: the routes of wmm/server/enterprise_api.py
from .enterprise_api import PUBLIC as _ENTERPRISE_PUBLIC, RULES as _ENTERPRISE_RULES  # noqa: E402

RULES.update(_ENTERPRISE_RULES)

# 2.12: the routes of wmm/server/routes212.py
from .routes212 import RULES as _PLUS_RULES  # noqa: E402

RULES.update(_PLUS_RULES)

# 2.13: the routes of wmm/server/routes213.py (the Backup tab of Storage)
from .routes213 import RULES as _BACKUP_RULES  # noqa: E402

RULES.update(_BACKUP_RULES)

# 2.20: the routes of wmm/server/routes220.py (performance and disk)
from .routes220 import RULES as _SPEED_RULES  # noqa: E402

RULES.update(_SPEED_RULES)

# 2.21: the routes of wmm/server/routes221.py (the network)
from .routes221 import RULES as _NET_RULES  # noqa: E402

RULES.update(_NET_RULES)

# 2.22: the routes of wmm/server/routes222.py (privacy, programs, updates)
from .routes222 import RULES as _CARE_RULES  # noqa: E402

RULES.update(_CARE_RULES)

# 2.23: the routes of wmm/server/routes223.py (printers, time of use, rescue drive)
from .routes223 import RULES as _HELP_RULES  # noqa: E402

RULES.update(_HELP_RULES)

# 2.24: the routes of wmm/server/routes224.py (the icon next to the clock)
from .routes224 import RULES as _NAV_RULES  # noqa: E402

RULES.update(_NAV_RULES)

# 2.29: the routes of wmm/server/routes226.py (the removal of the program)
from .routes226 import RULES as _START_RULES  # noqa: E402

RULES.update(_START_RULES)

# 2.27: the routes of wmm/server/routes227.py (the agents)
from .routes227 import PERSONAL as _AGENTS_PERSONAL, RULES as _AGENTS_RULES  # noqa: E402

RULES.update(_AGENTS_RULES)
PERSONAL |= _AGENTS_PERSONAL

# 2.28: the routes of wmm/server/routes228.py (talking with the agents, their notes, tasks and models)
from .routes228 import PERSONAL as _TEAM_PERSONAL, RULES as _TEAM_RULES  # noqa: E402

RULES.update(_TEAM_RULES)
PERSONAL |= _TEAM_PERSONAL
PUBLIC |= _ENTERPRISE_PUBLIC
