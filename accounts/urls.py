from django.urls import path

from . import views

urlpatterns = [
	path("login/", views.login_view, name="login"),
	path("api/v1/auth/login", views.login_api, name="api-login"),
	path("logout/", views.logout_view, name="logout"),
	path("guru/pwa-setup/", views.pwa_setup, name="pwa-setup"),
	path("api/v1/push/public-key", views.push_public_key, name="push-public-key"),
	path("api/v1/push/subscribe", views.push_subscribe, name="push-subscribe"),
	path("api/v1/push/unsubscribe", views.push_unsubscribe, name="push-unsubscribe"),
	path("role-home/", views.role_home, name="role-home"),
]