import io
import json
import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from .models import Item, StudentProfile

TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix='osas_test_media_')


def _make_test_image(name='test.png'):
    buffer = io.BytesIO()
    img = Image.new('RGB', (24, 24), color=(4, 85, 226))
    img.save(buffer, format='PNG')
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type='image/png')


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class ApiEndpointsTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)
    def setUp(self):
        self.staff_user = User.objects.create_user(
            username='staff1',
            email='staff1@osas.local',
            password='StrongPassword123!',
            first_name='OSAS',
            last_name='Staff',
            is_staff=True,
        )
        self.member_user = User.objects.create_user(
            username='member1',
            email='member1@osas.local',
            password='StrongPassword123!',
            is_staff=False,
        )
        self.item = Item.objects.create(
            finder_name='Juan Dela Cruz',
            department='BSIT',
            year_section='4-A',
            item_name='Black wallet',
            item_description='Small leather item with card slots',
            location_found='Library',
        )

    def test_unauthenticated_requests_return_401(self):
        res = self.client.get('/api/items/')
        self.assertEqual(res.status_code, 401)
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)

    def test_cors_preflight_headers(self):
        res = self.client.options(
            '/api/items/',
            HTTP_ORIGIN='http://localhost:5173',
        )
        self.assertEqual(res.status_code, 204)
        self.assertEqual(res['Access-Control-Allow-Origin'], 'http://localhost:5173')
        self.assertEqual(res['Access-Control-Allow-Credentials'], 'true')

    def test_register_login_profile_and_logout(self):
        csrf_res = self.client.get('/api/auth/csrf/')
        self.assertEqual(csrf_res.status_code, 200)
        self.assertIn('csrfToken', csrf_res.json())

        reg_res = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'username': 'newstudent',
                'email': 'student@osas.local',
                'first_name': 'Ana',
                'last_name': 'Reyes',
                'student_id': '2026-099',
                'department': 'BSIT',
                'year_section': '2-A',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            }),
            content_type='application/json',
        )
        self.assertEqual(reg_res.status_code, 201)
        self.assertEqual(reg_res.json()['verification_status'], 'pending')
        self.assertIn('verify', reg_res.json()['message'].lower())
        student = User.objects.get(username='newstudent')
        student_profile = StudentProfile.objects.get(user=student)
        self.assertFalse(student.is_active)
        self.assertEqual(student_profile.student_id, '2026-099')
        self.assertEqual(student_profile.verification_status, 'pending')

        duplicate_student_id = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'username': 'anotherstudent',
                'first_name': 'Alex',
                'last_name': 'Santos',
                'student_id': '2026-099',
                'department': 'BSIT',
                'year_section': '2-A',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            }),
            content_type='application/json',
        )
        self.assertEqual(duplicate_student_id.status_code, 400)
        self.assertIn('student_id', duplicate_student_id.json()['errors'])

        pending_login = self.client.post(
            '/api/auth/login/',
            data=json.dumps({
                'username': 'newstudent',
                'password': 'StrongPassword123!',
            }),
            content_type='application/json',
        )
        self.assertEqual(pending_login.status_code, 403)
        self.assertIn('awaiting OSAS verification', pending_login.json()['detail'])

        self.client.force_login(self.member_user)
        unauthorized_review = self.client.patch(
            f'/api/users/{student.pk}/',
            data=json.dumps({'verification_status': 'active'}),
            content_type='application/json',
        )
        self.assertEqual(unauthorized_review.status_code, 403)

        self.client.force_login(self.staff_user)
        review_res = self.client.patch(
            f'/api/users/{student.pk}/',
            data=json.dumps({'verification_status': 'active'}),
            content_type='application/json',
        )
        self.assertEqual(review_res.status_code, 200)
        self.assertEqual(review_res.json()['user']['student_id'], '2026-099')
        self.assertEqual(review_res.json()['user']['verification_status'], 'active')

        login_res = self.client.post(
            '/api/auth/login/',
            data=json.dumps({
                'username': 'newstudent',
                'password': 'StrongPassword123!',
            }),
            content_type='application/json',
        )
        self.assertEqual(login_res.status_code, 200)

        me_res = self.client.get('/api/auth/me/')
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()['user']['student_id'], '2026-099')

        patch_res = self.client.patch(
            '/api/auth/me/',
            data=json.dumps({'first_name': 'Maria Ana'}),
            content_type='application/json',
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()['user']['first_name'], 'Maria Ana')

        logout_res = self.client.post('/api/auth/logout/')
        self.assertEqual(logout_res.status_code, 200)
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)

    def test_items_crud_and_claim_processing(self):
        self.client.force_login(self.staff_user)

        list_res = self.client.get('/api/items/', {'q': 'wallet'})
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()['items']), 1)

        create_res = self.client.post(
            '/api/items/',
            {
                'finder_name': 'Alex Santos',
                'department': 'BSA',
                'year_section': '2-B',
                'item_name': 'Silver Tumbler',
                'item_description': 'Stainless steel tumbler with blue cap',
                'location_found': 'Canteen',
                'date_received': '2026-12-01',
                'consent_given': 'true',
                'finder_photo': _make_test_image('tumbler.png'),
            },
        )
        self.assertEqual(create_res.status_code, 201)
        created_id = create_res.json()['item']['id']
        self.assertIsNotNone(create_res.json()['item']['finder_photo'])

        patch_res = self.client.patch(
            f'/api/items/{created_id}/',
            data=json.dumps({'location_found': 'Gymnasium'}),
            content_type='application/json',
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()['item']['location_found'], 'Gymnasium')

        bad_claim = self.client.post(
            f'/api/items/{created_id}/process-claim/',
            data=json.dumps({
                'claimant_name': 'Claimant One',
                'claimant_id_number': '2026-001',
                'claimant_year_section': '1-A',
                'claimant_department': 'BSIT',
                'claimant_description': 'Blue cap tumbler',
                'status': 'Claimed',
                'ownership_verified': False,
            }),
            content_type='application/json',
        )
        self.assertEqual(bad_claim.status_code, 400)
        self.assertIn('ownership_verified', bad_claim.json()['errors'])

        good_claim = self.client.post(
            f'/api/items/{created_id}/process-claim/',
            {
                'claimant_name': 'Claimant One',
                'claimant_id_number': '2026-001',
                'claimant_year_section': '1-A',
                'claimant_department': 'BSIT',
                'claimant_description': 'Blue cap tumbler',
                'status': 'Claimed',
                'ownership_verified': 'true',
                'claimant_photo': _make_test_image('claimant.png'),
            },
        )
        self.assertEqual(good_claim.status_code, 200)
        self.assertEqual(good_claim.json()['item']['status'], 'Claimed')
        self.assertIsNotNone(good_claim.json()['item']['date_claimed'])

        analytics_res = self.client.get('/api/analytics/')
        self.assertEqual(analytics_res.status_code, 200)
        self.assertEqual(analytics_res.json()['summary']['total_items'], 2)
        self.assertEqual(analytics_res.json()['summary']['claimed_items'], 1)

        notif_res = self.client.get('/api/notifications/')
        self.assertEqual(notif_res.status_code, 200)
        self.assertEqual(len(notif_res.json()['notifications']), 2)

        del_res = self.client.delete(f'/api/items/{created_id}/')
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(Item.objects.filter(pk=created_id).exists())

    def test_staff_user_management_permissions(self):
        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get('/api/users/').status_code, 403)

        self.client.force_login(self.staff_user)
        list_res = self.client.get('/api/users/')
        self.assertEqual(list_res.status_code, 200)
        self.assertGreaterEqual(len(list_res.json()['users']), 2)

    def test_members_cannot_access_staff_inventory_routes(self):
        self.client.force_login(self.member_user)
        restricted_api_paths = (
            '/api/items/',
            f'/api/items/{self.item.pk}/',
            '/api/analytics/',
            '/api/notifications/',
        )
        for path in restricted_api_paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 403)

        self.assertEqual(self.client.post('/api/items/', data={}).status_code, 403)
        self.assertEqual(
            self.client.patch(f'/api/items/{self.item.pk}/', data={}).status_code,
            403,
        )
        self.assertEqual(self.client.delete(f'/api/items/{self.item.pk}/').status_code, 403)
        self.assertEqual(
            self.client.post(f'/api/items/{self.item.pk}/process-claim/', data={}).status_code,
            403,
        )

        restricted_page_paths = (
            '/',
            '/items/add/',
            f'/items/{self.item.pk}/',
            f'/items/{self.item.pk}/process/',
            '/media/finder_photos/private.jpg',
        )
        for path in restricted_page_paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 302)

    @override_settings(MAX_IMAGE_UPLOAD_SIZE=16, MAX_REQUEST_UPLOAD_SIZE=64)
    def test_uploaded_files_are_limited_before_form_processing(self):
        self.client.force_login(self.staff_user)
        response = self.client.post(
            '/api/items/',
            {
                'finder_name': 'Alex Santos',
                'department': 'BSA',
                'year_section': '2-B',
                'item_name': 'Umbrella',
                'item_description': 'Blue umbrella',
                'location_found': 'Library',
                'finder_photo': SimpleUploadedFile(
                    'oversized.png',
                    b'x' * 32,
                    content_type='image/png',
                ),
            },
        )
        self.assertEqual(response.status_code, 400)
