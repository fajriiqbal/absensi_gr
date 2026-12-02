from django.test import TestCase
from django.urls import reverse

from accounts.models import PushSubscription, UserGuru


class LoginPageTests(TestCase):
    def test_root_redirects_to_login(self):
        response = self.client.get("/")
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)

    def test_superuser_defaults_to_admin_role(self):
        admin_user = UserGuru.objects.create_superuser(
            username="root",
            nip="900000",
            nama_lengkap="Administrator",
            email="admin@example.test",
            password="StrongPass123!",
        )
        self.assertEqual(admin_user.role, "admin")

    def test_superuser_home_opens_admin_dashboard(self):
        admin_user = UserGuru.objects.create_superuser(
            username="root2",
            nip="900003",
            nama_lengkap="Administrator Dua",
            email="admin2@example.test",
            password="StrongPass123!",
        )
        self.client.force_login(admin_user)
        response = self.client.get(reverse("role-home"))
        self.assertRedirects(response, reverse("admin-dashboard"), fetch_redirect_response=False)

    def test_login_page_renders_and_login_uses_nip(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "NIP")
        self.assertContains(response, "/static/app/images/logo-madrasah.png?v=4")
        self.assertContains(response, "/pwa/icon/v5/64.png")
        self.assertContains(response, "/pwa/icon/v5/180.png")
        self.assertContains(response, "/pwa/manifest-v5.json")
        UserGuru.objects.create_user(
            username="guru", nip="198002", nama_lengkap="Guru Dua", email="guru2@example.test", password="StrongPass123!"
        )
        response = self.client.post(reverse("login"), {"username": "198002", "password": "StrongPass123!"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("role-home"))

    def test_api_login_returns_only_basic_account_data(self):
        UserGuru.objects.create_user(
            username="guru", nip="198003", nama_lengkap="Guru Tiga", email="guru3@example.test", password="StrongPass123!"
        )
        response = self.client.post(reverse("api-login"), {"nip": "198003", "password": "StrongPass123!"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["role"], "guru")
        self.assertNotIn("password", response.json()["user"])

    def test_pwa_setup_renders_install_status_and_root_worker(self):
        teacher = UserGuru.objects.create_user(
            username="pwa-guru", nip="198004", nama_lengkap="Guru PWA", email="pwa@example.test", password="StrongPass123!"
        )
        self.client.force_login(teacher)
        response = self.client.get(reverse("pwa-setup"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "install-status")
        self.assertContains(response, "/service-worker.js")
        self.assertContains(response, 'id="push-toggle" class="button button-muted">Aktifkan</button>')

    def test_push_subscription_can_be_saved_and_removed(self):
        teacher = UserGuru.objects.create_user(
            username="push-guru",
            nip="198005",
            nama_lengkap="Guru Push",
            email="push@example.test",
            password="StrongPass123!",
        )
        self.client.force_login(teacher)
        subscription = {
            "endpoint": "https://push.example.test/subscription/1",
            "keys": {"p256dh": "p256dh-value", "auth": "auth-value"},
        }
        response = self.client.post(
            reverse("push-subscribe"),
            data=subscription,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(PushSubscription.objects.filter(user=teacher, endpoint=subscription["endpoint"]).exists())

        response = self.client.post(
            reverse("push-unsubscribe"),
            data={"endpoint": subscription["endpoint"]},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PushSubscription.objects.filter(user=teacher).exists())