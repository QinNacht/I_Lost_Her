from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class ClaimNormalizationMigrationTests(TransactionTestCase):
    migrate_from = ('portal', '0005_studentclaim_studentnotification_and_more')
    migrate_to = ('portal', '0006_normalize_claims')

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps

        User = old_apps.get_model('auth', 'User')
        Item = old_apps.get_model('portal', 'Item')
        StudentProfile = old_apps.get_model('portal', 'StudentProfile')
        StudentClaim = old_apps.get_model('portal', 'StudentClaim')
        StudentNotification = old_apps.get_model('portal', 'StudentNotification')

        student = User.objects.create(
            username='migration-student',
            first_name='Ava',
            last_name='Santos',
        )
        StudentProfile.objects.create(
            user=student,
            student_id='migration-2026',
            department='BSIT',
            year_section='2-A',
            verification_status='active',
        )
        self.legacy_claimed_item = Item.objects.create(
            finder_name='Finder',
            department='BSIT',
            year_section='1-A',
            item_name='Legacy claimed item',
            item_description='A legacy claim',
            location_found='Library',
            status='Claimed',
            claimant_name=None,
            claimant_id_number='old-001',
            claimant_year_section='3-B',
            claimant_department='BSIT',
            claimant_description='Recognized a unique mark',
            ownership_verified=True,
        )
        self.legacy_unclaimed_item = Item.objects.create(
            finder_name='Finder',
            department='BSIT',
            year_section='1-A',
            item_name='Legacy unclaimed item',
            item_description='Unclaimed with retained claimant data',
            location_found='Library',
            claimant_name='Prior Claimant',
            claimant_id_number='old-002',
        )
        self.student_item = Item.objects.create(
            finder_name='Finder',
            department='BSIT',
            year_section='1-A',
            item_name='Student-claimed item',
            item_description='Claimed through the student flow',
            location_found='Library',
            status='Claimed',
        )
        student_claim = StudentClaim.objects.create(
            student=student,
            item=self.student_item,
            status='approved',
            signature_data=b'signature',
            signature_format='PNG',
        )
        self.student_claim_id = student_claim.pk
        StudentNotification.objects.create(
            student=student,
            claim=student_claim,
            title='Claim approved',
            message='Your claim was approved.',
        )

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_migration_preserves_claims_notifications_and_item_status(self):
        from portal.models import Claim, Item, StudentNotification

        legacy_claimed = Claim.objects.get(
            item_id=self.legacy_claimed_item.pk,
            status='approved',
        )
        legacy_unclaimed = Claim.objects.get(
            item_id=self.legacy_unclaimed_item.pk,
            status='legacy',
        )
        student_claim = Claim.objects.get(pk=self.student_claim_id)

        self.assertEqual(legacy_claimed.claimant_id_number, 'old-001')
        self.assertEqual(legacy_claimed.claimant_name, '')
        self.assertEqual(legacy_unclaimed.claimant_name, 'Prior Claimant')
        self.assertEqual(student_claim.signature_data, b'signature')
        self.assertEqual(student_claim.claimant_id_number, 'migration-2026')
        self.assertEqual(
            StudentNotification.objects.get(claim_id=self.student_claim_id).claim_id,
            self.student_claim_id,
        )
        self.assertEqual(Item.objects.get(pk=self.legacy_claimed_item.pk).status, 'Claimed')
        self.assertEqual(Item.objects.get(pk=self.legacy_unclaimed_item.pk).status, 'Unclaimed')
        self.assertEqual(Item.objects.get(pk=self.student_item.pk).status, 'Claimed')
        self.assertNotIn('status', {field.name for field in Item._meta.fields})
