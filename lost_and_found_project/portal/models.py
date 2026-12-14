from django.conf import settings
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.functional import cached_property


class ItemQuerySet(models.QuerySet):
    def with_latest_claim_status(self):
        latest_status = Claim.objects.filter(
            item_id=models.OuterRef('pk'),
        ).order_by('-pk').values('status')[:1]
        return self.annotate(_latest_claim_status=models.Subquery(latest_status))

    def with_status(self, status):
        items = self.with_latest_claim_status()
        if status == 'Claimed':
            return items.filter(_latest_claim_status='approved')
        if status == 'Unclaimed':
            return items.filter(
                models.Q(_latest_claim_status__isnull=True)
                | ~models.Q(_latest_claim_status='approved')
            )
        return items.none()


class StudentProfile(models.Model):
    VERIFICATION_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('active', 'Active'),
        ('rejected', 'Rejected'),
        ('suspended', 'Suspended'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
    )
    student_id = models.CharField(max_length=32, unique=True)
    department = models.CharField(max_length=100)
    year_section = models.CharField(max_length=40)
    verification_status = models.CharField(
        max_length=10,
        choices=VERIFICATION_STATUS_CHOICES,
        default='pending',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} ({self.student_id})"


class Item(models.Model):
    STATUS_CHOICES = [
        ('Unclaimed', 'Unclaimed'),
        ('Claimed', 'Claimed'),
    ]
    objects = ItemQuerySet.as_manager()

    # FR-01: Finder Intake
    finder_name = models.CharField(max_length=100)
    department = models.CharField(max_length=50)
    year_section = models.CharField(max_length=20)
    item_name = models.CharField(max_length=150)
    item_description = models.TextField()
    location_found = models.CharField(max_length=100)
    date_received = models.DateField(default=timezone.localdate)

    # FR-02 & FR-03: Consent & Finder Photo
    consent_given = models.BooleanField(default=False, help_text="Finder consented to photo")
    finder_photo = models.ImageField(upload_to='finder_photos/', blank=True, null=True)

    @cached_property
    def latest_claim(self):
        prefetched_claims = getattr(self, '_prefetched_objects_cache', {}).get('claims')
        if prefetched_claims is not None:
            return max(prefetched_claims, key=lambda claim: claim.pk, default=None)
        return self.claims.order_by('-pk').first()

    @property
    def status(self):
        claim = self.latest_claim
        return 'Claimed' if claim and claim.status == 'approved' else 'Unclaimed'

    @property
    def claimant_name(self):
        return self.latest_claim.claimant_name if self.latest_claim else ''

    @property
    def claimant_id_number(self):
        return self.latest_claim.claimant_id_number if self.latest_claim else ''

    @property
    def claimant_year_section(self):
        return self.latest_claim.claimant_year_section if self.latest_claim else ''

    @property
    def claimant_department(self):
        return self.latest_claim.claimant_department if self.latest_claim else ''

    @property
    def claimant_photo(self):
        return self.latest_claim.claimant_photo if self.latest_claim else None

    @property
    def claimant_description(self):
        return self.latest_claim.claimant_description if self.latest_claim else ''

    @property
    def ownership_verified(self):
        return self.latest_claim.ownership_verified if self.latest_claim else False

    @property
    def date_claimed(self):
        return self.latest_claim.date_claimed if self.latest_claim else None

    def __str__(self):
        return f"{self.item_name} - {self.status}"


class Claim(models.Model):
    STATUS_CHOICES = [
        ('submitted', 'Submitted'),
        ('under_review', 'Under review'),
        ('approved', 'Approved'),
        ('declined', 'Declined'),
        ('withdrawn', 'Withdrawn'),
        ('reversed', 'Reversed'),
        ('legacy', 'Legacy record'),
    ]
    ACTIVE_STATUSES = ('submitted', 'under_review')

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='claims',
    )
    item = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name='claims',
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')
    claimant_name = models.CharField(max_length=100, blank=True)
    claimant_id_number = models.CharField(max_length=20, blank=True)
    claimant_year_section = models.CharField(max_length=20, blank=True)
    claimant_department = models.CharField(max_length=50, blank=True)
    claimant_photo = models.ImageField(upload_to='claimant_photos/', blank=True, null=True)
    claimant_description = models.TextField(blank=True)
    ownership_verified = models.BooleanField(default=False)
    signature_data = models.BinaryField(null=True, blank=True)
    signature_format = models.CharField(max_length=10, blank=True)
    signature_consent = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='reviewed_claims',
    )
    date_claimed = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ('-submitted_at', '-pk')
        constraints = [
            models.UniqueConstraint(
                fields=('student', 'item'),
                condition=models.Q(status__in=('submitted', 'under_review')),
                name='unique_active_student_item_claim',
            ),
        ]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        item = self._state.fields_cache.get('item')
        if item is not None:
            item.__dict__.pop('latest_claim', None)
            getattr(item, '_prefetched_objects_cache', {}).pop('claims', None)

    def __str__(self):
        return f"Claim #{self.pk} for {self.item.item_name} ({self.status})"


class StudentNotification(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_notifications',
    )
    claim = models.ForeignKey(
        Claim,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications',
    )
    title = models.CharField(max_length=150)
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-created_at', '-pk')

    def __str__(self):
        return f"{self.student.username}: {self.title}"