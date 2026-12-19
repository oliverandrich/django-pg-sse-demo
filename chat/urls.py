# SPDX-License-Identifier: MIT
# URL Configuration
# https://docs.djangoproject.com/en/6.1/topics/http/urls/

import re
from urllib.parse import urlsplit

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import include, path, re_path

from chat import login
from chat.views import direct, index, room, send, serve_static

urlpatterns = [
    # Our urls
    path("", index),
    path("room/<slug:slug>/", room, name="room"),
    path("dm/<str:username>/", direct, name="direct"),
    path("send/", send, name="send"),
    path("login/", login.LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    # Admin area
    path("admin/", admin.site.urls),
    path("events/", include("django_pg_sse.urls")),
    # Django browser reload
    path("__reload__/", include("django_browser_reload.urls")),
]

# Static files from the app directories in DEBUG. serve_static checks DEBUG per request and
# returns 404 without it; file_serving.py serves STATIC_ROOT in production.
if not urlsplit(settings.STATIC_URL).netloc:
    prefix = re.escape(settings.STATIC_URL.lstrip("/"))
    urlpatterns += [re_path(rf"^{prefix}(?P<path>.*)$", serve_static)]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
