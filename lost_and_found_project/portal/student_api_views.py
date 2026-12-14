import base64
from functools import wraps

from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .api_views import _json_error, _parse_json_body, _require_staff
from .models import Claim, Item, StudentNotification, StudentProfile
from .serializers import (
    NotificationReadSerializer,
    StaffClaimReviewSerializer,
    StaffClaimSerializer,
    StudentClaimSerializer,
    StudentClaimSubmissionSerializer,
    StudentDashboardSerializer,
    StudentItemSerializer,
    StudentLandingItemSerializer,
    StudentNotificationSerializer,
    StudentNotificationsResponseSerializer,
)


def _require_student(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _json_error('Authentication required.', status=401)

        try:
            profile = request.user.student_profile
        except StudentProfile.DoesNotExist:
            return _json_error('An active student account is required.', status=403)

        if not request.user.is_active or profile.verification_status != 'active':
            return _json_error('An active, verified student account is required.', status=403)

        request.student_profile = profile
        return view_func(request, *args, **kwargs)

    return wrapped


def _serialize_student_item(item):
    return StudentItemSerializer(item).data


def _serialize_claim(claim, include_student=False):
    serializer_class = StaffClaimSerializer if include_student else StudentClaimSerializer
    return serializer_class(claim).data


def _serialize_notification(notification):
    return StudentNotificationSerializer(notification).data


def _create_claim_notification(claim, title, message):
    StudentNotification.objects.create(
        student=claim.student,
        claim=claim,
        title=title,
        message=message,
    )


@require_GET
def api_student_landing_items(request):
    items = Item.objects.with_status('Unclaimed').order_by('-date_received', '-pk')[:6]
    return JsonResponse({
        'items': StudentLandingItemSerializer(items, many=True).data,
    })


@_require_student
@require_GET
def api_student_dashboard(request):
    claims = Claim.objects.filter(student=request.user).select_related('item')
    recent_claims = claims[:5]
    recent_notifications = StudentNotification.objects.filter(
        student=request.user,
    )[:5]
    payload = {
        'summary': {
            'active_claims': claims.filter(
                status__in=Claim.ACTIVE_STATUSES,
            ).count(),
            'approved_claims': claims.filter(status='approved').count(),
            'declined_claims': claims.filter(status='declined').count(),
        },
        'recent_claims': recent_claims,
        'recent_notifications': recent_notifications,
        'recent_items': Item.objects.with_status('Unclaimed').order_by(
            '-date_received',
            '-pk',
        )[:6],
    }
    return JsonResponse(StudentDashboardSerializer(payload).data)


@_require_student
@require_GET
def api_student_items(request):
    items = Item.objects.with_status('Unclaimed')
    search = request.GET.get('q', '').strip()
    location = request.GET.get('location', '').strip()
    if search:
        items = items.filter(
            Q(item_name__icontains=search)
            | Q(item_description__icontains=search)
            | Q(location_found__icontains=search)
        )
    if location:
        items = items.filter(location_found__icontains=location)

    try:
        limit = min(max(int(request.GET.get('limit', '20')), 1), 100)
        offset = max(int(request.GET.get('offset', '0')), 0)
    except ValueError:
        return _json_error('Limit and offset must be integers.', status=400)

    total = items.count()
    items = items.order_by('-date_received', '-pk')[offset:offset + limit]
    return JsonResponse({
        'items': [_serialize_student_item(item) for item in items],
        'total': total,
        'limit': limit,
        'offset': offset,
    })


@_require_student
@require_GET
def api_student_item_detail(request, item_id):
    item = get_object_or_404(Item.objects.with_status('Unclaimed'), pk=item_id)
    return JsonResponse({'item': _serialize_student_item(item)})


@_require_student
@require_http_methods(['GET', 'POST'])
def api_student_item_claims(request, item_id):
    if request.method == 'GET':
        return JsonResponse({
            'claims': [
                _serialize_claim(claim)
                for claim in Claim.objects.filter(
                    student=request.user,
                    item_id=item_id,
                ).select_related('item')
            ],
        })

    item = get_object_or_404(Item, pk=item_id)
    data = request.POST.copy()
    data.update(request.FILES)
    serializer = StudentClaimSubmissionSerializer(data=data)
    if not serializer.is_valid():
        return _json_error(
            'A valid e-signature and signature consent are required.',
            status=400,
            errors=serializer.errors,
        )

    signature = serializer.validated_data['signature']
    signature.seek(0)
    signature_data = signature.read()
    signature_format = signature.image.format

    try:
        with transaction.atomic():
            item = Item.objects.select_for_update().get(pk=item.pk)
            if item.status != 'Unclaimed':
                return _json_error('This item is no longer available to claim.', status=409)

            existing_claim = Claim.objects.filter(
                student=request.user,
                item=item,
                status__in=Claim.ACTIVE_STATUSES,
            ).exists()
            if existing_claim:
                return _json_error(
                    'You already have an active claim for this item.',
                    status=409,
                )

            claim = Claim.objects.create(
                student=request.user,
                item=item,
                claimant_name=(
                    f'{request.user.first_name} {request.user.last_name}'.strip()
                    or request.user.username
                ),
                claimant_id_number=request.student_profile.student_id,
                claimant_year_section=request.student_profile.year_section,
                claimant_department=request.student_profile.department,
                signature_data=signature_data,
                signature_format=signature_format,
                signature_consent=serializer.validated_data['signature_consent'],
            )
    except IntegrityError:
        return _json_error(
            'You already have an active claim for this item.',
            status=409,
        )

    return JsonResponse(
        {
            'claim': _serialize_claim(claim),
            'message': 'Claim request submitted to OSAS.',
        },
        status=201,
    )


@_require_student
@require_GET
def api_student_claims(request):
    claims = Claim.objects.filter(student=request.user).select_related('item')
    return JsonResponse({'claims': [_serialize_claim(claim) for claim in claims]})


@_require_student
@require_POST
def api_student_withdraw_claim(request, claim_id):
    with transaction.atomic():
        claim = get_object_or_404(
            Claim.objects.select_for_update().select_related('item'),
            pk=claim_id,
            student=request.user,
        )
        if claim.status not in Claim.ACTIVE_STATUSES:
            return _json_error(
                'Only submitted or under-review claims can be withdrawn.',
                status=409,
            )

        claim.status = 'withdrawn'
        claim.signature_data = None
        claim.signature_format = ''
        claim.save(update_fields=[
            'status',
            'signature_data',
            'signature_format',
            'updated_at',
        ])

    return JsonResponse({
        'claim': _serialize_claim(claim),
        'message': 'Claim withdrawn and its e-signature deleted.',
    })


@_require_student
@require_GET
def api_student_notifications(request):
    notifications = StudentNotification.objects.filter(student=request.user)
    payload = {
        'notifications': notifications[:100],
        'unread_count': notifications.filter(read_at__isnull=True).count(),
    }
    return JsonResponse(StudentNotificationsResponseSerializer(payload).data)


@_require_student
@require_http_methods(['PATCH'])
def api_student_notification_detail(request, notification_id):
    data = _parse_json_body(request)
    if data is None:
        return _json_error('A boolean is_read value is required.', status=400)
    serializer = NotificationReadSerializer(data=data)
    if not serializer.is_valid():
        return _json_error(
            'A boolean is_read value is required.',
            status=400,
            errors=serializer.errors,
        )

    notification = get_object_or_404(
        StudentNotification,
        pk=notification_id,
        student=request.user,
    )
    notification.read_at = (
        timezone.now() if serializer.validated_data['is_read'] else None
    )
    notification.save(update_fields=['read_at'])
    return JsonResponse({'notification': _serialize_notification(notification)})


@_require_staff
@require_GET
def api_staff_claims(request):
    claims = Claim.objects.filter(student__isnull=False).select_related(
        'item',
        'student',
        'student__student_profile',
    )
    status = request.GET.get('status', '').strip()
    if status:
        valid_statuses = {
            choice[0] for choice in Claim.STATUS_CHOICES
            if choice[0] not in {'legacy', 'reversed'}
        }
        if status not in valid_statuses:
            return _json_error('Invalid claim status filter.', status=400)
        claims = claims.filter(status=status)
    return JsonResponse({
        'claims': [
            _serialize_claim(claim, include_student=True)
            for claim in claims[:200]
        ],
    })


@_require_staff
@require_POST
def api_staff_review_claim(request, claim_id):
    data = _parse_json_body(request)
    if data is None:
        return _json_error('Invalid JSON payload.', status=400)

    serializer = StaffClaimReviewSerializer(data=data)
    if not serializer.is_valid():
        return _json_error(
            'Select under_review, approved, or declined.',
            status=400,
            errors=serializer.errors,
        )
    new_status = serializer.validated_data['status']

    with transaction.atomic():
        claim = get_object_or_404(
            Claim.objects.filter(student__isnull=False)
            .select_for_update()
            .select_related('item', 'student'),
            pk=claim_id,
        )
        if claim.status not in Claim.ACTIVE_STATUSES:
            return _json_error('This claim has already been resolved.', status=409)
        if new_status == 'under_review' and claim.status != 'submitted':
            return _json_error('Only submitted claims can be moved under review.', status=409)
        if new_status == 'approved' and claim.item.status != 'Unclaimed':
            return _json_error('This item is no longer available to claim.', status=409)

        claim.status = new_status
        claim.reviewed_by = request.user
        claim.reviewed_at = timezone.now()
        if new_status == 'approved':
            claim.date_claimed = timezone.localdate()
            claim.ownership_verified = True
            try:
                profile = claim.student.student_profile
            except StudentProfile.DoesNotExist:
                profile = None
            full_name = f'{claim.student.first_name} {claim.student.last_name}'.strip()
            claim.claimant_name = claim.claimant_name or full_name or claim.student.username
            if profile:
                claim.claimant_id_number = claim.claimant_id_number or profile.student_id
                claim.claimant_department = (
                    claim.claimant_department or profile.department
                )
                claim.claimant_year_section = (
                    claim.claimant_year_section or profile.year_section
                )
            title = 'Claim approved'
            message = f'Your claim for {claim.item.item_name} was approved by OSAS.'
        elif new_status == 'declined':
            claim.signature_data = None
            claim.signature_format = ''
            title = 'Claim declined'
            message = f'Your claim for {claim.item.item_name} was declined by OSAS.'
        else:
            title = 'Claim under review'
            message = f'OSAS is reviewing your claim for {claim.item.item_name}.'

        claim.save()
        _create_claim_notification(claim, title, message)

    return JsonResponse({
        'claim': _serialize_claim(claim),
        'message': 'Claim status updated.',
    })


@staff_member_required
def claim_slip(request, claim_id):
    claim = get_object_or_404(
        Claim.objects.select_related('item', 'student', 'student__student_profile'),
        pk=claim_id,
        status='approved',
        student__isnull=False,
    )
    if not claim.signature_data:
        return HttpResponse('The e-signature is no longer available.', status=410)

    try:
        profile = claim.student.student_profile
    except ObjectDoesNotExist:
        return HttpResponse('Student profile not found.', status=404)

    signature_mime = {
        'PNG': 'image/png',
        'JPEG': 'image/jpeg',
    }.get(claim.signature_format)
    if not signature_mime:
        return HttpResponse('Unsupported signature image format.', status=415)

    signature_data_uri = (
        f'data:{signature_mime};base64,'
        f'{base64.b64encode(bytes(claim.signature_data)).decode("ascii")}'
    )
    return render(request, 'portal/claim_slip.html', {
        'claim': claim,
        'student_name': (
            f'{claim.student.first_name} {claim.student.last_name}'.strip()
            or claim.student.username
        ),
        'year_section': profile.year_section,
        'signature_data_uri': signature_data_uri,
    })
