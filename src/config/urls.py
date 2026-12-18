"""Root URL configuration for Specialty Coffee Group Tracker."""

from django.contrib import admin
from django.urls import include, path

from coffee.api import api
from coffee.health import health_liveness, health_readiness

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("health", health_liveness, name="health-liveness"),
    path("health/ready", health_readiness, name="health-readiness"),
    path("api/v1/", api.urls),
]
