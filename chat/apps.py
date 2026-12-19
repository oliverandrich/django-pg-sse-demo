# SPDX-License-Identifier: MIT
from importlib import import_module

from django.apps import AppConfig
from django.core import checks
from django.db.models.signals import pre_migrate


class ProjectConfig(AppConfig):
    # The package this module lives in, whatever the project is called.
    name = __name__.rpartition(".")[0]

    def ready(self) -> None:
        log_config = import_module(f"{self.name}.log_config")
        # Here, not in settings: evaluating the settings again would replace the processor list
        # that cached loggers hold.
        log_config.configure()
        log_config.connect()
        project_checks = import_module(f"{self.name}.checks")
        checks.register(project_checks.check_secret_key)
        # A deploy check: the worker serves no HTTP and needs no host names.
        checks.register(project_checks.check_allowed_hosts, deploy=True)
        cache = import_module(f"{self.name}.cache")
        pre_migrate.connect(cache.create_cache_tables, sender=self)
        from django_pg_sse.presence import presence_changed

        events = import_module(f"{self.name}.events")
        presence_changed.connect(events.show_who_is_here, dispatch_uid="chat.show_who_is_here")
