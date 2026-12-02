from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import UserGuru
from attendance.models import AbsensiLog
from core.push_notifications import send_push_notification


class Command(BaseCommand):
    help = "Mengirim pengingat Web Push presensi masuk atau pulang."

    def add_arguments(self, parser):
        parser.add_argument(
            "jenis",
            choices=("masuk", "pulang"),
            help="Jenis pengingat yang akan dikirim.",
        )

    def handle(self, *args, **options):
        today = timezone.localdate()
        if options["jenis"] == "masuk":
            attended_ids = AbsensiLog.objects.filter(tanggal=today).values_list("guru_id", flat=True)
            users = UserGuru.objects.filter(role="guru", is_active=True).exclude(pk__in=attended_ids)
            title = "Pengingat presensi masuk"
            body = "Anda belum melakukan presensi masuk hari ini."
            url = "/guru/scan"
        else:
            users = UserGuru.objects.filter(
                role="guru",
                is_active=True,
                absensilogs__tanggal=today,
                absensilogs__waktu_pulang__isnull=True,
            ).distinct()
            title = "Pengingat presensi pulang"
            body = "Belum ada pencatatan presensi pulang untuk Anda hari ini."
            url = "/guru/scan"

        sent = send_push_notification(users, title, body, url)
        self.stdout.write(self.style.SUCCESS(f"Terkirim ke {sent} langganan perangkat."))
