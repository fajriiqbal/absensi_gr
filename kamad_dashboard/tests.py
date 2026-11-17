from datetime import date, datetime, time, timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from accounts.models import UserGuru
from attendance.models import AbsensiLog, JadwalPelajaranIzin, PengajuanIzin
from attendance.schedule import record_attendance_event
from core.models import PengaturanWaktuPresensi


class DashboardTests(TestCase):
    def test_live_feed_shows_approved_sick_and_late_leave_notes_only(self):
        kamad = UserGuru.objects.create_user(
            username="dashboard-leave-kamad",
            nip="900015",
            nama_lengkap="Kamad Izin",
            email="dashboard-leave-kamad@example.test",
            password="test-password-123",
            role="kamad",
        )
        sick_teacher = UserGuru.objects.create_user(
            username="dashboard-sick-teacher",
            nip="900016",
            nama_lengkap="Guru Sakit",
            email="dashboard-sick@example.test",
            password="test-password-123",
        )
        late_teacher = UserGuru.objects.create_user(
            username="dashboard-late-teacher",
            nip="900017",
            nama_lengkap="Guru Terlambat",
            email="dashboard-late@example.test",
            password="test-password-123",
        )
        regular_teacher = UserGuru.objects.create_user(
            username="dashboard-regular-teacher",
            nip="900018",
            nama_lengkap="Guru Biasa",
            email="dashboard-regular@example.test",
            password="test-password-123",
        )
        today = timezone.localdate()
        AbsensiLog.objects.create(
            guru=late_teacher,
            tanggal=today,
            metode_scan="izin_telat",
            status="terlambat",
        )
        AbsensiLog.objects.create(
            guru=regular_teacher,
            tanggal=today,
            metode_scan="qr_tv",
            status="hadir",
        )
        PengajuanIzin.objects.create(
            guru=sick_teacher,
            jenis_izin="sakit",
            tgl_mulai=today,
            tgl_selesai=today,
            alasan="Sakit",
            status_approval="disetujui",
        )
        PengajuanIzin.objects.create(
            guru=late_teacher,
            jenis_izin="datang_terlambat",
            tgl_mulai=today,
            tgl_selesai=today,
            jam_datang_diminta=time(9, 0),
            alasan="Keperluan",
            status_approval="disetujui",
        )
        PengajuanIzin.objects.create(
            guru=regular_teacher,
            jenis_izin="datang_terlambat",
            tgl_mulai=today,
            tgl_selesai=today,
            jam_datang_diminta=time(9, 0),
            alasan="Belum disetujui",
        )
        self.client.force_login(kamad)

        response = self.client.get(reverse("kamad-live-feed"))

        self.assertEqual(response.status_code, 200)
        items_by_nip = {item["nip"]: item for item in response.json()["items"]}
        self.assertEqual(items_by_nip[sick_teacher.nip]["keterangan_izin"], ["Izin sakit"])
        self.assertEqual(
            items_by_nip[late_teacher.nip]["keterangan_izin"],
            ["Izin datang terlambat"],
        )
        self.assertEqual(items_by_nip[regular_teacher.nip]["keterangan_izin"], [])
        self.assertNotIn(
            sick_teacher.nama_lengkap,
            [teacher["nama"] for teacher in response.json()["belum_absen"]],
        )

    def test_live_feed_lists_active_teachers_without_today_attendance(self):
        kamad = UserGuru.objects.create_user(
            username="dashboard-live-kamad",
            nip="900010",
            nama_lengkap="Kamad Live",
            email="dashboard-live-kamad@example.test",
            password="test-password-123",
            role="kamad",
        )
        present_teacher = UserGuru.objects.create_user(
            username="dashboard-present-teacher",
            nip="900011",
            nama_lengkap="Guru Sudah Absen",
            email="dashboard-present@example.test",
            password="test-password-123",
        )
        missing_teacher = UserGuru.objects.create_user(
            username="dashboard-missing-teacher",
            nip="900012",
            nama_lengkap="Guru Belum Absen",
            email="dashboard-missing@example.test",
            password="test-password-123",
        )
        inactive_teacher = UserGuru.objects.create_user(
            username="dashboard-inactive-teacher",
            nip="900013",
            nama_lengkap="Guru Nonaktif",
            email="dashboard-inactive@example.test",
            password="test-password-123",
            is_active=False,
        )
        AbsensiLog.objects.create(
            guru=present_teacher,
            tanggal=timezone.localdate(),
            metode_scan="qr_tv",
        )
        self.client.force_login(kamad)

        response = self.client.get(reverse("kamad-live-feed"))

        self.assertEqual(response.status_code, 200)
        missing_teachers = response.json()["belum_absen"]
        self.assertEqual(missing_teachers, [{"nama": missing_teacher.nama_lengkap, "nip": missing_teacher.nip}])
        self.assertNotIn(present_teacher.nama_lengkap, [teacher["nama"] for teacher in missing_teachers])
        self.assertNotIn(inactive_teacher.nama_lengkap, [teacher["nama"] for teacher in missing_teachers])

    def test_kamad_dashboard_displays_missing_attendance_table(self):
        kamad = UserGuru.objects.create_user(
            username="dashboard-table-kamad",
            nip="900014",
            nama_lengkap="Kamad Tabel",
            email="dashboard-table-kamad@example.test",
            password="test-password-123",
            role="kamad",
        )
        self.client.force_login(kamad)

        response = self.client.get(reverse("kamad-dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Guru belum absen hari ini")
        self.assertContains(response, "Semua guru aktif sudah tercatat absen hari ini.")


class ApprovalTests(TestCase):
    def test_kamad_can_approve_pending_leave(self):
        media_dir = TemporaryDirectory()
        self.addCleanup(media_dir.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media_dir.name, MEDIA_ENCRYPTION_KEY="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="))
        proof_storage = PengajuanIzin._meta.get_field("file_bukti").storage
        original_location = proof_storage.location
        proof_storage.location = media_dir.name
        self.addCleanup(setattr, proof_storage, "location", original_location)
        kamad = UserGuru.objects.create_user(
            username="kamad", nip="900001", nama_lengkap="Kepala", email="kamad@example.test", password="StrongPass123!", role="kamad"
        )
        teacher = UserGuru.objects.create_user(
            username="guru", nip="900002", nama_lengkap="Guru", email="guru@example.test", password="StrongPass123!"
        )
        leave = PengajuanIzin.objects.create(
            guru=teacher,
            jenis_izin="sakit",
            tgl_mulai=date.today(),
            tgl_selesai=date.today() + timedelta(days=1),
            alasan="Sakit",
            file_bukti=SimpleUploadedFile("bukti.txt", b"dokumen-rahasia"),
        )
        self.client.force_login(kamad)
        with open(leave.file_bukti.path, "rb") as stored_file:
            self.assertNotEqual(stored_file.read(), b"dokumen-rahasia")
        evidence = self.client.get(reverse("private-leave-document", args=(leave.pk,)))
        self.assertEqual(evidence.status_code, 200)
        self.assertEqual(b"".join(evidence.streaming_content), b"dokumen-rahasia")
        response = self.client.post(reverse("approve-leave", args=(leave.pk,)), {"decision": "disetujui"})
        self.assertEqual(response.status_code, 200)
        leave.refresh_from_db()
        self.assertEqual(leave.status_approval, "disetujui")
        self.assertEqual(leave.approved_by, kamad)

    def test_kamad_and_tu_can_approve_early_departure_requests(self):
        kamad = UserGuru.objects.create_user(
            username="early-leave-kamad",
            nip="900003",
            nama_lengkap="Kepala",
            email="early-kamad@example.test",
            password="test-password-123",
            role="kamad",
        )
        operator = UserGuru.objects.create_user(
            username="early-leave-operator",
            nip="900004",
            nama_lengkap="Tata Usaha",
            email="early-tu@example.test",
            password="test-password-123",
            is_staff=True,
        )
        teacher = UserGuru.objects.create_user(
            username="early-leave-teacher",
            nip="900005",
            nama_lengkap="Guru",
            email="early-teacher@example.test",
            password="test-password-123",
        )
        other_teacher = UserGuru.objects.create_user(
            username="early-leave-other",
            nip="900006",
            nama_lengkap="Guru Lain",
            email="early-other@example.test",
            password="test-password-123",
        )
        departure_date = timezone.localdate() + timedelta(days=1)

        def create_request(guru, departure):
            return PengajuanIzin.objects.create(
                guru=guru,
                jenis_izin="pulang_awal",
                tgl_mulai=departure_date,
                tgl_selesai=departure_date,
                jam_pulang_diminta=departure,
                alasan="Keperluan keluarga.",
            )

        tu_request = create_request(teacher, time(9, 0))
        kamad_request = create_request(other_teacher, time(11, 0))

        self.client.force_login(operator)
        queue = self.client.get(reverse("leave-approvals"))
        self.assertEqual(queue.status_code, 200)
        self.assertContains(queue, teacher.nama_lengkap)
        self.assertContains(queue, other_teacher.nama_lengkap)
        response = self.client.post(reverse("approve-leave", args=(tu_request.pk,)), {"decision": "disetujui"})
        self.assertEqual(response.status_code, 200)
        tu_request.refresh_from_db()
        self.assertEqual(tu_request.approved_by, operator)
        self.assertFalse(AbsensiLog.objects.filter(guru=teacher, tanggal=departure_date).exists())

        self.client.force_login(kamad)
        response = self.client.post(reverse("approve-leave", args=(kamad_request.pk,)), {"decision": "disetujui"})
        self.assertEqual(response.status_code, 200)
        kamad_request.refresh_from_db()
        self.assertEqual(kamad_request.approved_by, kamad)

    def test_approval_fills_existing_attendance_checkout_at_requested_time(self):
        kamad = UserGuru.objects.create_user(
            username="early-checkout-kamad",
            nip="900020",
            nama_lengkap="Kepala",
            email="early-checkout-kamad@example.test",
            password="test-password",
            role="kamad",
        )
        teacher = UserGuru.objects.create_user(
            username="early-checkout-teacher",
            nip="900021",
            nama_lengkap="Guru",
            email="early-checkout-teacher@example.test",
            password="test-password",
        )
        today = timezone.localdate()
        departure = time(12, 0)
        leave = PengajuanIzin.objects.create(
            guru=teacher,
            jenis_izin="pulang_awal",
            tgl_mulai=today,
            tgl_selesai=today,
            jam_pulang_diminta=departure,
            alasan="Keperluan keluarga.",
        )
        attendance = AbsensiLog.objects.create(
            guru=teacher,
            tanggal=today,
            waktu_masuk=timezone.now(),
            metode_scan="qr_tv",
        )
        self.client.force_login(kamad)

        response = self.client.post(reverse("approve-leave", args=(leave.pk,)), {"decision": "disetujui"})

        self.assertEqual(response.status_code, 200)
        attendance.refresh_from_db()
        self.assertEqual(
            attendance.waktu_pulang,
            timezone.make_aware(datetime.combine(today, departure), timezone.get_current_timezone()),
        )
        self.assertEqual(attendance.status_pulang, "pulang_cepat")

    def test_late_arrival_approval_records_requested_time_and_checkout_scan_works(self):
        operator = UserGuru.objects.create_user(
            username="late-arrival-operator",
            nip="900022",
            nama_lengkap="TU",
            email="late-arrival-operator@example.test",
            password="test-password",
            is_staff=True,
        )
        teacher = UserGuru.objects.create_user(
            username="late-arrival-teacher",
            nip="900023",
            nama_lengkap="Guru Terlambat",
            email="late-arrival-teacher@example.test",
            password="test-password",
        )
        settings_obj = PengaturanWaktuPresensi.get_settings()
        settings_obj.jam_mulai_masuk = time(5, 0)
        settings_obj.batas_terlambat = time(7, 30)
        settings_obj.jam_mulai_pulang = time(12, 0)
        settings_obj.jam_pulang_normal = time(13, 40)
        settings_obj.save()
        arrival_date = timezone.localdate() + timedelta(days=1)
        requested_arrival = time(9, 0)
        leave = PengajuanIzin.objects.create(
            guru=teacher,
            jenis_izin="datang_terlambat",
            tgl_mulai=arrival_date,
            tgl_selesai=arrival_date,
            jam_datang_diminta=requested_arrival,
            alasan="Keperluan keluarga.",
        )
        self.client.force_login(operator)

        response = self.client.post(reverse("approve-leave", args=(leave.pk,)), {"decision": "disetujui"})

        self.assertEqual(response.status_code, 200)
        attendance = AbsensiLog.objects.get(guru=teacher, tanggal=arrival_date)
        self.assertEqual(
            attendance.waktu_masuk,
            timezone.make_aware(
                datetime.combine(arrival_date, requested_arrival),
                timezone.get_current_timezone(),
            ),
        )
        self.assertEqual(attendance.status, "terlambat")
        self.assertEqual(attendance.metode_scan, "izin_telat")

        checkout = timezone.make_aware(
            datetime.combine(arrival_date, time(13, 40)),
            timezone.get_current_timezone(),
        )
        attendance, event = record_attendance_event(teacher, method="qr_tv", now=checkout)
        self.assertEqual(event, "pulang")
        self.assertEqual(attendance.waktu_pulang, checkout)
        self.assertEqual(attendance.status_pulang, "tepat_waktu")

    def test_operator_cannot_approve_regular_leave(self):
        operator = UserGuru.objects.create_user(
            username="regular-leave-operator",
            nip="900007",
            nama_lengkap="TU",
            email="regular-tu@example.test",
            password="test-password-123",
            is_staff=True,
        )
        teacher = UserGuru.objects.create_user(
            username="regular-leave-teacher",
            nip="900008",
            nama_lengkap="Guru",
            email="regular-teacher@example.test",
            password="test-password-123",
        )
        leave = PengajuanIzin.objects.create(
            guru=teacher,
            jenis_izin="izin",
            tgl_mulai=timezone.localdate(),
            tgl_selesai=timezone.localdate(),
            alasan="Keperluan.",
            file_bukti="bukti.pdf",
        )
        self.client.force_login(operator)

        response = self.client.post(reverse("approve-leave", args=(leave.pk,)), {"decision": "disetujui"})

        self.assertEqual(response.status_code, 403)
        leave.refresh_from_db()
        self.assertEqual(leave.status_approval, "pending")

    def test_teacher_cannot_open_approval_queue(self):
        teacher = UserGuru.objects.create_user(
            username="approval-queue-teacher",
            nip="900009",
            nama_lengkap="Guru",
            email="approval-teacher@example.test",
            password="test-password-123",
        )
        self.client.force_login(teacher)

        self.assertEqual(self.client.get(reverse("leave-approvals")).status_code, 404)


class LeaveReportTests(TestCase):
    def test_kamad_exports_monthly_leave_history_and_summary(self):
        media_dir = TemporaryDirectory()
        self.addCleanup(media_dir.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media_dir.name, MEDIA_ENCRYPTION_KEY="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="))
        proof_storage = PengajuanIzin._meta.get_field("file_bukti").storage
        original_location = proof_storage.location
        proof_storage.location = media_dir.name
        self.addCleanup(setattr, proof_storage, "location", original_location)
        kamad = UserGuru.objects.create_user(
            username="leave-report-kamad", nip="900040", nama_lengkap="Kamad Rekap", email="leave-report-kamad@example.test", password="StrongPass123!", role="kamad"
        )
        teacher = UserGuru.objects.create_user(
            username="leave-report-guru", nip="198040", nama_lengkap="Guru Rekap", email="leave-report-guru@example.test", password="StrongPass123!"
        )
        leave = PengajuanIzin.objects.create(
            guru=teacher,
            jenis_izin="sakit",
            tgl_mulai=date.today(),
            tgl_selesai=date.today(),
            alasan="Sakit",
            file_bukti=SimpleUploadedFile("bukti.pdf", b"%PDF bukti", content_type="application/pdf"),
        )
        JadwalPelajaranIzin.objects.create(
            pengajuan=leave,
            hari="senin",
            tanggal=date(2026, 10, 19),
            mapel_diampu="IPA",
            jam_pelajaran_diampu="Jam ke-1",
            mapel_lukiran="Matematika",
            jam_lukiran="Jam ke-2",
            keterangan_kelas="VII-A",
            guru_lukiran=UserGuru.objects.create_user(
                username="leave-report-buddy", nip="198042", nama_lengkap="Guru Rekan", email="leave-report-buddy@example.test", password="StrongPass123!"
            ),
        )
        self.client.force_login(kamad)
        today = timezone.localdate()
        params = {"bulan": today.month, "tahun": today.year}
        preview = self.client.get(reverse("leave-report"), params)
        self.assertEqual(preview.status_code, 200)
        self.assertContains(preview, "Histori perizinan bulanan")
        self.assertContains(preview, "data-download-progress")
        params["aksi"] = "xlsx"
        response = self.client.get(reverse("leave-report"), params)
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        self.assertEqual(workbook["Ringkasan"]["B2"].value, 1)
        self.assertEqual(workbook["Ringkasan"]["B5"].value, 1)
        self.assertEqual(workbook["Histori Perizinan"].max_row, 2)
        self.assertEqual(workbook["Rincian Jam Lukiran"].max_row, 2)
        self.assertEqual(workbook["Rincian Jam Lukiran"]["F2"].value, "IPA")
        self.assertEqual(workbook["Rincian Jam Lukiran"]["J2"].value, "VII-A")

    def test_teacher_cannot_open_kamad_leave_report(self):
        teacher = UserGuru.objects.create_user(
            username="leave-report-unauthorized", nip="198041", nama_lengkap="Guru", email="leave-report-unauth@example.test", password="StrongPass123!"
        )
        self.client.force_login(teacher)
        self.assertEqual(self.client.get(reverse("leave-report")).status_code, 404)