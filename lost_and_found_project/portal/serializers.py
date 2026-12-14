from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework import serializers

from .models import Claim, Item, StudentNotification, StudentProfile


class APIUserSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    student_id = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    year_section = serializers.SerializerMethodField()
    verification_status = serializers.SerializerMethodField()
    date_joined = serializers.SerializerMethodField()
    last_login = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'full_name',
            'is_staff',
            'is_superuser',
            'is_active',
            'role',
            'date_joined',
            'last_login',
            'student_id',
            'department',
            'year_section',
            'verification_status',
        )

    def get_full_name(self, user):
        return f'{user.first_name} {user.last_name}'.strip() or user.username

    def get_role(self, user):
        if user.is_superuser:
            return 'Administrator'
        return 'Staff' if user.is_staff else 'Member'

    def _student_profile(self, user):
        try:
            return user.student_profile
        except StudentProfile.DoesNotExist:
            return None

    def get_student_id(self, user):
        profile = self._student_profile(user)
        return profile.student_id if profile else None

    def get_department(self, user):
        profile = self._student_profile(user)
        return profile.department if profile else None

    def get_year_section(self, user):
        profile = self._student_profile(user)
        return profile.year_section if profile else None

    def get_verification_status(self, user):
        profile = self._student_profile(user)
        return profile.verification_status if profile else None

    def get_date_joined(self, user):
        return user.date_joined.isoformat() if user.date_joined else None

    def get_last_login(self, user):
        return user.last_login.isoformat() if user.last_login else None


class ItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    finder_name = serializers.CharField()
    department = serializers.CharField()
    year_section = serializers.CharField()
    item_name = serializers.CharField()
    item_description = serializers.CharField()
    location_found = serializers.CharField()
    date_received = serializers.DateField(allow_null=True)
    consent_given = serializers.BooleanField()
    finder_photo = serializers.SerializerMethodField()
    status = serializers.CharField()
    claimant_name = serializers.CharField(allow_blank=True)
    claimant_id_number = serializers.CharField(allow_blank=True)
    claimant_year_section = serializers.CharField(allow_blank=True)
    claimant_department = serializers.CharField(allow_blank=True)
    claimant_photo = serializers.SerializerMethodField()
    claimant_description = serializers.CharField(allow_blank=True)
    ownership_verified = serializers.BooleanField()
    date_claimed = serializers.DateField(allow_null=True)

    def _file_url(self, field):
        if not field:
            return None
        request = self.context.get('request')
        try:
            url = field.url
        except ValueError:
            return None
        return request.build_absolute_uri(url) if request else url

    def get_finder_photo(self, item):
        return self._file_url(item.finder_photo)

    def get_claimant_photo(self, item):
        return self._file_url(item.claimant_photo)


class ItemIntakeSerializer(serializers.ModelSerializer):
    clear_finder_photo = serializers.BooleanField(write_only=True, required=False)

    class Meta:
        model = Item
        fields = (
            'finder_name',
            'department',
            'year_section',
            'item_name',
            'item_description',
            'location_found',
            'date_received',
            'consent_given',
            'finder_photo',
            'clear_finder_photo',
        )

    def validate_finder_photo(self, photo):
        if photo and photo.size > settings.MAX_IMAGE_UPLOAD_SIZE:
            raise serializers.ValidationError('Image files must be 5 MB or smaller.')
        return photo

    def create(self, validated_data):
        validated_data.pop('clear_finder_photo', None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        clear_photo = validated_data.pop('clear_finder_photo', False)
        if clear_photo and 'finder_photo' not in validated_data:
            instance.finder_photo = None
        return super().update(instance, validated_data)


class ClaimProcessingSerializer(serializers.Serializer):
    claimant_name = serializers.CharField(required=False, allow_blank=True, max_length=100)
    claimant_id_number = serializers.CharField(required=False, allow_blank=True, max_length=20)
    claimant_year_section = serializers.CharField(required=False, allow_blank=True, max_length=20)
    claimant_department = serializers.CharField(required=False, allow_blank=True, max_length=50)
    claimant_photo = serializers.ImageField(required=False, allow_null=True)
    claimant_description = serializers.CharField(required=False, allow_blank=True)
    clear_claimant_photo = serializers.BooleanField(required=False, write_only=True)
    status = serializers.ChoiceField(choices=Item.STATUS_CHOICES, required=False)
    ownership_verified = serializers.BooleanField(required=False)

    def validate_claimant_photo(self, photo):
        if photo and photo.size > settings.MAX_IMAGE_UPLOAD_SIZE:
            raise serializers.ValidationError('Image files must be 5 MB or smaller.')
        return photo

    def validate(self, attrs):
        status = attrs.get('status', self.context['item'].status)
        if status == 'Claimed':
            for field in (
                'claimant_name',
                'claimant_id_number',
                'claimant_year_section',
                'claimant_department',
                'claimant_description',
            ):
                value = attrs.get(field, getattr(self.context['item'], field))
                if not value:
                    raise serializers.ValidationError({
                        field: ['This field is required to process a claim.'],
                    })
            ownership_verified = attrs.get(
                'ownership_verified',
                self.context['item'].ownership_verified,
            )
            if not ownership_verified:
                raise serializers.ValidationError({
                    'ownership_verified': [
                        'Verify ownership before marking this item as claimed.',
                    ],
                })
        return attrs


class StudentRegistrationSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    student_id = serializers.CharField(max_length=32)
    department = serializers.CharField(max_length=100)
    year_section = serializers.CharField(max_length=40)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_username(self, username):
        username = username.strip()
        if not username:
            raise serializers.ValidationError('Username is required.')
        if User.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError('A user with this username already exists.')
        return username

    def validate_email(self, email):
        email = email.strip()
        if email and User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return email

    def validate_student_id(self, student_id):
        student_id = student_id.strip()
        if not student_id:
            raise serializers.ValidationError('Student ID is required.')
        if StudentProfile.objects.filter(student_id__iexact=student_id).exists():
            raise serializers.ValidationError('A student account with this ID already exists.')
        return student_id

    def validate(self, attrs):
        for field in ('first_name', 'last_name', 'department', 'year_section'):
            attrs[field] = attrs[field].strip()
            if not attrs[field]:
                raise serializers.ValidationError({field: ['This field is required.']})
        if attrs['password'] != attrs['confirm_password']:
            raise serializers.ValidationError({
                'confirm_password': ['Passwords do not match.'],
            })
        candidate = User(
            username=attrs['username'],
            email=attrs.get('email', ''),
            first_name=attrs['first_name'],
            last_name=attrs['last_name'],
        )
        try:
            validate_password(attrs['password'], user=candidate)
        except ValidationError as exc:
            raise serializers.ValidationError({'password': exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        validated_data.pop('confirm_password')
        password = validated_data.pop('password')
        profile_data = {
            'student_id': validated_data.pop('student_id'),
            'department': validated_data.pop('department'),
            'year_section': validated_data.pop('year_section'),
        }
        user = User.objects.create_user(
            **validated_data,
            password=password,
            is_active=False,
        )
        StudentProfile.objects.create(user=user, **profile_data)
        return user


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class ProfileUpdateSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    current_password = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        write_only=True,
    )
    new_password = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        write_only=True,
    )

    def validate_email(self, email):
        user = self.context['request'].user
        email = email.strip()
        if email and User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise serializers.ValidationError('This email address is already in use.')
        return email

    def validate(self, attrs):
        new_password = attrs.get('new_password')
        if new_password:
            user = self.context['request'].user
            current_password = attrs.get('current_password', '')
            if not current_password or not user.check_password(current_password):
                raise serializers.ValidationError({
                    'current_password': ['Current password is incorrect.'],
                })
            try:
                validate_password(new_password, user=user)
            except ValidationError as exc:
                raise serializers.ValidationError({'new_password': exc.messages}) from exc
        return attrs

    def update(self, user, validated_data):
        new_password = validated_data.pop('new_password', '')
        validated_data.pop('current_password', None)
        for field in ('email', 'first_name', 'last_name'):
            if field in validated_data:
                setattr(user, field, validated_data[field])
        if new_password:
            user.set_password(new_password)
        user.save()
        return user


class AdminUserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    is_staff = serializers.BooleanField(default=False)
    is_active = serializers.BooleanField(default=True)

    def validate_username(self, username):
        username = username.strip()
        if User.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError('A user with this username already exists.')
        return username

    def validate_email(self, email):
        email = email.strip()
        if email and User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return email

    def validate(self, attrs):
        candidate = User(
            username=attrs['username'],
            email=attrs.get('email', ''),
            first_name=attrs.get('first_name', ''),
            last_name=attrs.get('last_name', ''),
        )
        try:
            validate_password(attrs['password'], user=candidate)
        except ValidationError as exc:
            raise serializers.ValidationError({'password': exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(**validated_data, password=password)


class AdminUserUpdateSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    is_staff = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)
    verification_status = serializers.ChoiceField(
        choices=StudentProfile.VERIFICATION_STATUS_CHOICES,
        required=False,
    )
    password = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        write_only=True,
    )

    def validate_email(self, email):
        target = self.instance
        email = email.strip()
        if email and User.objects.filter(email__iexact=email).exclude(pk=target.pk).exists():
            raise serializers.ValidationError('This email address is already in use.')
        return email

    def validate(self, attrs):
        request = self.context['request']
        target = self.instance
        try:
            student_profile = target.student_profile
        except StudentProfile.DoesNotExist:
            student_profile = None

        if target.is_superuser and not request.user.is_superuser:
            raise serializers.ValidationError(
                'Only superusers can modify an administrator account.'
            )
        if 'verification_status' in attrs:
            if student_profile is None:
                raise serializers.ValidationError({
                    'verification_status': [
                        'This account does not have a student verification record.',
                    ],
                })
            if target.pk == request.user.pk and attrs['verification_status'] != 'active':
                raise serializers.ValidationError({
                    'verification_status': ['You cannot deactivate your own account.'],
                })
        if 'is_active' in attrs and 'verification_status' not in attrs:
            if target.pk == request.user.pk and not attrs['is_active']:
                raise serializers.ValidationError({
                    'is_active': ['You cannot deactivate your own account.'],
                })
        if 'is_staff' in attrs and target.pk == request.user.pk:
            if not attrs['is_staff'] and not target.is_superuser:
                raise serializers.ValidationError({
                    'is_staff': ['You cannot remove your own staff privileges.'],
                })

        password = attrs.get('password')
        if password:
            try:
                validate_password(password, user=target)
            except ValidationError as exc:
                raise serializers.ValidationError({'password': exc.messages}) from exc
        return attrs

    def update(self, target, validated_data):
        try:
            student_profile = target.student_profile
        except StudentProfile.DoesNotExist:
            student_profile = None
        password = validated_data.pop('password', '')
        verification_status = validated_data.pop('verification_status', None)
        for field in ('email', 'first_name', 'last_name', 'is_staff'):
            if field in validated_data:
                setattr(target, field, validated_data[field])

        if verification_status is not None:
            student_profile.verification_status = verification_status
            target.is_active = verification_status == 'active'
        elif 'is_active' in validated_data:
            target.is_active = validated_data['is_active']
            if student_profile:
                student_profile.verification_status = (
                    'active' if target.is_active else 'suspended'
                )

        if password:
            target.set_password(password)
        with transaction.atomic():
            target.save()
            if student_profile:
                student_profile.save()
        return target


class StudentItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = Item
        fields = ('id', 'item_name', 'item_description', 'location_found', 'date_received')


class StudentLandingItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = Item
        fields = ('id', 'item_name', 'location_found', 'date_received')


class StudentClaimSubmissionSerializer(serializers.Serializer):
    signature = serializers.ImageField()
    signature_consent = serializers.BooleanField()

    def validate_signature_consent(self, consent):
        if not consent:
            raise serializers.ValidationError(
                'Consent is required before submitting a claim.'
            )
        return consent

    def validate_signature(self, signature):
        if signature.size > 512 * 1024:
            raise serializers.ValidationError('Signature image must be 512 KB or smaller.')
        if signature.image.format not in {'PNG', 'JPEG'}:
            raise serializers.ValidationError('Upload a PNG or JPEG signature image.')
        return signature


class StudentClaimSerializer(serializers.ModelSerializer):
    item_id = serializers.IntegerField(read_only=True)
    item_name = serializers.CharField(source='item.item_name', read_only=True)
    can_withdraw = serializers.SerializerMethodField()

    class Meta:
        model = Claim
        fields = (
            'id',
            'item_id',
            'item_name',
            'status',
            'submitted_at',
            'updated_at',
            'reviewed_at',
            'date_claimed',
            'can_withdraw',
        )

    def get_can_withdraw(self, claim):
        return claim.status in Claim.ACTIVE_STATUSES


class StaffClaimSerializer(StudentClaimSerializer):
    student = serializers.SerializerMethodField()

    class Meta(StudentClaimSerializer.Meta):
        fields = StudentClaimSerializer.Meta.fields + ('student',)

    def get_student(self, claim):
        if not claim.student_id:
            return None
        try:
            profile = claim.student.student_profile
        except StudentProfile.DoesNotExist:
            profile = None
        full_name = f'{claim.student.first_name} {claim.student.last_name}'.strip()
        return {
            'id': claim.student_id,
            'username': claim.student.username,
            'full_name': full_name or claim.student.username,
            'student_id': profile.student_id if profile else None,
            'department': profile.department if profile else None,
            'year_section': profile.year_section if profile else None,
        }


class StudentNotificationSerializer(serializers.ModelSerializer):
    claim_id = serializers.IntegerField(read_only=True, allow_null=True)
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = StudentNotification
        fields = ('id', 'title', 'message', 'claim_id', 'created_at', 'read_at', 'is_read')

    def get_is_read(self, notification):
        return notification.read_at is not None


class NotificationReadSerializer(serializers.Serializer):
    is_read = serializers.BooleanField()


class StaffClaimReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=('under_review', 'approved', 'declined'))


class StudentDashboardSummarySerializer(serializers.Serializer):
    active_claims = serializers.IntegerField()
    approved_claims = serializers.IntegerField()
    declined_claims = serializers.IntegerField()


class StudentDashboardSerializer(serializers.Serializer):
    summary = StudentDashboardSummarySerializer()
    recent_claims = StudentClaimSerializer(many=True)
    recent_notifications = StudentNotificationSerializer(many=True)
    recent_items = StudentItemSerializer(many=True)


class StudentNotificationsResponseSerializer(serializers.Serializer):
    notifications = StudentNotificationSerializer(many=True)
    unread_count = serializers.IntegerField()


class StaffNotificationSerializer(serializers.Serializer):
    id = serializers.CharField()
    item_id = serializers.IntegerField()
    item_name = serializers.CharField()
    type = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField()
    date = serializers.CharField(allow_null=True)
    status = serializers.CharField()


class AnalyticsSummarySerializer(serializers.Serializer):
    total_items = serializers.IntegerField()
    unclaimed_items = serializers.IntegerField()
    claimed_items = serializers.IntegerField()
    claim_rate = serializers.FloatField()
    verified_claims = serializers.IntegerField()
    consent_rate = serializers.FloatField()
    items_with_photos = serializers.IntegerField()
    avg_days_to_claim = serializers.FloatField(allow_null=True)


class DepartmentAnalyticsSerializer(serializers.Serializer):
    department = serializers.CharField()
    total = serializers.IntegerField()
    unclaimed = serializers.IntegerField()
    claimed = serializers.IntegerField()


class LocationAnalyticsSerializer(serializers.Serializer):
    location = serializers.CharField()
    total = serializers.IntegerField()
    unclaimed = serializers.IntegerField()
    claimed = serializers.IntegerField()


class MonthlyAnalyticsSerializer(serializers.Serializer):
    month = serializers.CharField()
    received = serializers.IntegerField()
    claimed = serializers.IntegerField()


class AnalyticsResponseSerializer(serializers.Serializer):
    summary = AnalyticsSummarySerializer()
    by_department = DepartmentAnalyticsSerializer(many=True)
    by_location = LocationAnalyticsSerializer(many=True)
    monthly_trend = MonthlyAnalyticsSerializer(many=True)
    recent_activity = ItemSerializer(many=True)
