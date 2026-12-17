"""Django Ninja API configuration for the coffee app."""

from ninja import NinjaAPI

api = NinjaAPI(
    title="Specialty Coffee Group Tracker API",
    version="1.0.0",
    urls_namespace="api-v1",
)
