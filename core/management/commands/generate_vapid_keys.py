import base64

from cryptography.hazmat.primitives import serialization
from django.core.management.base import BaseCommand
from py_vapid import Vapid


class Command(BaseCommand):
    help = "Membuat pasangan kunci VAPID untuk notifikasi Web Push."

    def handle(self, *args, **options):
        vapid = Vapid()
        vapid.generate_keys()
        private_pem = vapid.private_pem()
        public_der = vapid.public_key.public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        public_base64 = base64.urlsafe_b64encode(public_der).decode("ascii").rstrip("=")
        self.stdout.write("WEB_PUSH_VAPID_PUBLIC_KEY=" + public_base64)
        self.stdout.write("WEB_PUSH_VAPID_PRIVATE_KEY=")
        self.stdout.write(private_pem.decode("utf-8"))
        self.stdout.write("WEB_PUSH_VAPID_SUBJECT=mailto:admin@domain-sekolah.sch.id")
