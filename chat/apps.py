# SPDX-License-Identifier: MIT
from django.apps import AppConfig
from django.core.checks import register
from django.db.models.signals import pre_migrate


class ProjectConfig(AppConfig):
    # The package this module lives in, whatever the project is called.
    name = __name__.rpartition(".")[0]

    def ready(self) -> None:
        # Here, since the app registry is not ready when this module loads.
        from django_pg_sse.presence import presence_changed

        from chat import cache, checks, events, log_config

        # Here, not in settings: evaluating the settings again would replace the processor list
        # that cached loggers hold.
        log_config.configure()
        log_config.connect()

        register(checks.check_secret_key)
        # A deploy check: the worker serves no HTTP and needs no host names.
        register(checks.check_allowed_hosts, deploy=True)

        pre_migrate.connect(cache.create_cache_tables, sender=self)
        presence_changed.connect(events.show_who_is_here, dispatch_uid="chat.show_who_is_here")
