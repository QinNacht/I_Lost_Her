import base64
import io
import json

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from PIL import Image

from .models import Claim, Item, StudentNotification, StudentProfile


def _signature_upload():
    buffer = io.BytesIO()
    Image.new('RGBA', (120, 48), color=(0, 0, 0, 255)).save(buffer, format='PNG')
    return SimpleUploadedFile(
        'signature.png',
        buffer.getvalue(),
        content_type='image/png',
    )


class StudentApiTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username='student1',
            password='StrongPassword123!',
            first_name='Ava',
            last_name='Santos',
        )
        StudentProfile.objects.create(
            user=self.student,
            student_id='2026-001',
            department='BSIT',
            year_section='2-A',
            verification_status='active',
        )
        self.staff = User.objects.create_user(
            username='osas-staff',
            password='StrongPassword123!',
            is_staff=True,
        )
        self.item = Item.objects.create(
            finder_name='Private Finder',
            department='BSA',
            year_section='1-B',
            item_name='Blue umbrella',
            item_description='Blue umbrella with a wooden handle',
            location_found='Library',
        )

    def _submit_claim(self):
        return self.client.post(
            f'/api/student/items/{self.item.pk}/claims/',
            {
                'signature_consent': 'true',
                'signature': _signature_upload(),
            },
        )

    def test_public_landing_and_student_item_access_are_privacy_limited(self):
        landing = self.client.get('/api/student/landing-items/')
        self.assertEqual(landing.status_code, 200)
        self.assertEqual(len(landing.json()['items']), 1)
        self.assertNotIn('finder_name', landing.json()['items'][0])
        self.assertNotIn('item_description', landing.json()['items'][0])

        self.assertEqual(
            self.client.get(f'/api/student/items/{self.item.pk}/').status_code,
            401,
        )

        self.client.force_login(self.student)
        detail = self.client.get(f'/api/student/items/{self.item.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn('finder_name', detail.json()['item'])
        self.assertNotIn('claimant_id_number', detail.json()['item'])

        non_student = User.objects.create_user(
            username='regular-member',
            password='StrongPassword123!',
        )
        self.client.force_login(non_student)
        self.assertEqual(self.client.get('/api/student/items/').status_code, 403)

    def test_claim_requires_signature_and_consent_and_can_be_withdrawn(self):
        self.client.force_login(self.student)
        missing_signature = self.client.post(
            f'/api/student/items/{self.item.pk}/claims/',
            {'signature_consent': 'true'},
        )
        self.assertEqual(missing_signature.status_code, 400)
        self.assertIn('signature', missing_signature.json()['errors'])

        missing_consent = self.client.post(
            f'/api/student/items/{self.item.pk}/claims/',
            {'signature': _signature_upload()},
        )
        self.assertEqual(missing_consent.status_code, 400)
        self.assertIn('signature_consent', missing_consent.json()['errors'])

        submission = self._submit_claim()
        self.assertEqual(submission.status_code, 201)
        claim_id = submission.json()['claim']['id']
        claim = Claim.objects.get(pk=claim_id)
        self.assertTrue(claim.signature_data)
        self.assertNotIn('signature_data', submission.json()['claim'])
        self.assertEqual(self.client.get('/api/student/claims/').json()['claims'][0]['status'], 'submitted')
        self.assertEqual(
            self.client.get('/api/student/dashboard/').json()['summary']['active_claims'],
            1,
        )

        duplicate = self._submit_claim()
        self.assertEqual(duplicate.status_code, 409)

        self.client.force_login(self.staff)
        self.assertEqual(
            self.client.delete(f'/api/items/{self.item.pk}/').status_code,
            409,
        )

        self.client.force_login(self.student)
        withdrawn = self.client.post(f'/api/student/claims/{claim_id}/withdraw/')
        self.assertEqual(withdrawn.status_code, 200)
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'withdrawn')
        self.assertIsNone(claim.signature_data)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'Unclaimed')

    def test_staff_decisions_create_private_notifications_and_print_approved_slip(self):
        self.client.force_login(self.student)
        submission = self._submit_claim()
        self.assertEqual(submission.status_code, 201)
        declined_claim_id = submission.json()['claim']['id']

        self.client.force_login(self.staff)
        self.assertEqual(self.client.get('/api/claims/').status_code, 200)
        under_review = self.client.post(
            f'/api/claims/{declined_claim_id}/review/',
            data=json.dumps({'status': 'under_review'}),
            content_type='application/json',
        )
        self.assertEqual(under_review.status_code, 200)
        decline = self.client.post(
            f'/api/claims/{declined_claim_id}/review/',
            data=json.dumps({'status': 'declined'}),
            content_type='application/json',
        )
        self.assertEqual(decline.status_code, 200)
        declined_claim = Claim.objects.get(pk=declined_claim_id)
        self.assertEqual(declined_claim.status, 'declined')
        self.assertIsNone(declined_claim.signature_data)
        self.assertEqual(StudentNotification.objects.filter(student=self.student).count(), 2)

        self.client.force_login(self.student)
        notifications = self.client.get('/api/student/notifications/').json()
        self.assertEqual(notifications['unread_count'], 2)
        self.client.patch(
            f"/api/student/notifications/{notifications['notifications'][0]['id']}/",
            data=json.dumps({'is_read': True}),
            content_type='application/json',
        )
        self.assertEqual(self.client.get('/api/student/notifications/').json()['unread_count'], 1)
        second_submission = self._submit_claim()
        self.assertEqual(second_submission.status_code, 201)
        approved_claim_id = second_submission.json()['claim']['id']

        self.client.force_login(self.staff)
        approve = self.client.post(
            f'/api/claims/{approved_claim_id}/review/',
            data=json.dumps({'status': 'approved'}),
            content_type='application/json',
        )
        self.assertEqual(approve.status_code, 200)

        approved_claim = Claim.objects.get(pk=approved_claim_id)
        self.assertEqual(approved_claim.status, 'approved')
        self.assertTrue(approved_claim.signature_data)
        self.assertEqual(approved_claim.date_claimed, timezone.localdate())
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'Claimed')
        self.assertEqual(self.item.date_claimed, timezone.localdate())

        slip = self.client.get(f'/claims/{approved_claim_id}/slip/')
        self.assertEqual(slip.status_code, 200)
        self.assertContains(slip, 'Ava Santos')
        self.assertContains(slip, '2-A')
        signature_uri = (
            'data:image/png;base64,'
            + base64.b64encode(bytes(approved_claim.signature_data)).decode('ascii')
        )
        self.assertContains(slip, signature_uri)

        self.client.force_login(self.student)
        self.assertEqual(
            self.client.get(f'/claims/{approved_claim_id}/slip/').status_code,
            302,
        )
