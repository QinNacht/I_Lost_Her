from collections import defaultdict
from datetime import timedelta
from functools import wraps
import io
import json

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse, QueryDict
from django.http.multipartparser import MultiPartParser
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .claim_services import claim_form_initial, save_staff_claim
from .models import Claim, Item, StudentProfile
from .serializers import (
    AdminUserCreateSerializer,
    AdminUserUpdateSerializer,
    AnalyticsResponseSerializer,
    APIUserSerializer,
    ClaimProcessingSerializer,
    ItemIntakeSerializer,
    ItemSerializer,
    LoginSerializer,
    ProfileUpdateSerializer,
    StaffNotificationSerializer,
    StudentRegistrationSerializer,
)


def _json_error(detail, status=400, errors=None):
    payload = {'detail': detail}
    if errors:
        payload['errors'] = errors
    return JsonResponse(payload, status=status)


def _parse_json_body(request):
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _parse_multipart_or_json(request):
    content_type = request.content_type or ''
    if content_type.startswith('application/json'):
        parsed = _parse_json_body(request)
        if parsed is None:
            return None, None, 'Invalid JSON payload.'
        return parsed, {}, None

    if content_type.startswith('multipart/form-data'):
        if request.method == 'POST':
            return request.POST, request.FILES, None
        parser = MultiPartParser(
            request.META,
            io.BytesIO(request.body),
            request.upload_handlers,
            request.encoding,
        )
        post_data, files_data = parser.parse()
        return post_data, files_data, None

    if request.method == 'POST':
        return request.POST, request.FILES, None

    return QueryDict(request.body), {}, None


def _require_auth(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _json_error('Authentication required.', status=401)
        return view_func(request, *args, **kwargs)

    return wrapped


def _require_staff(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _json_error('Authentication required.', status=401)
        if not (request.user.is_staff or request.user.is_superuser):
            return _json_error('Staff privileges are required for this action.', status=403)
        return view_func(request, *args, **kwargs)

    return wrapped


def _serialize_user(user):
    return APIUserSerializer(user).data


def _serialize_item(item, request):
    return ItemSerializer(item, context={'request': request}).data


@require_GET
@ensure_csrf_cookie
def api_csrf(request):
    return JsonResponse({'csrfToken': get_token(request)})


@require_POST
def api_login(request):
    data = _parse_json_body(request)
    if data is None:
        return _json_error('Invalid JSON payload.', status=400)

    serializer = LoginSerializer(data=data)
    if not serializer.is_valid():
        return _json_error(
            'Username and password are required.',
            status=400,
            errors=serializer.errors,
        )
    username = serializer.validated_data['username'].strip()
    password = serializer.validated_data['password']

    user = authenticate(request, username=username, password=password)
    if user is None:
        candidate = User.objects.filter(username__iexact=username).first()
        if candidate and candidate.check_password(password) and not candidate.is_active:
            try:
                student_profile = candidate.student_profile
            except StudentProfile.DoesNotExist:
                student_profile = None
            if student_profile:
                status_messages = {
                    'pending': 'Your account is awaiting OSAS verification.',
                    'rejected': 'Your student account was not verified. Please contact OSAS.',
                    'suspended': 'Your student account is suspended. Please contact OSAS.',
                }
                message = status_messages.get(student_profile.verification_status)
                if message:
                    return _json_error(message, status=403)
        return _json_error('Invalid username or password.', status=401)
    if not user.is_active:
        return _json_error('This account has been deactivated.', status=403)

    login(request, user)
    return JsonResponse({
        'user': _serialize_user(user),
        'csrfToken': get_token(request),
        'message': 'Signed in successfully.',
    })


@require_POST
def api_register(request):
    data = _parse_json_body(request)
    if data is None:
        return _json_error('Invalid JSON payload.', status=400)

    serializer = StudentRegistrationSerializer(data=data)
    if not serializer.is_valid():
        return _json_error(
            'Registration validation failed.',
            status=400,
            errors=serializer.errors,
        )

    with transaction.atomic():
        user = serializer.save()
    profile = user.student_profile

    return JsonResponse(
        {
            'verification_status': profile.verification_status,
            'message': 'Registration submitted. OSAS must verify your student details before you can sign in.',
        },
        status=201,
    )


@require_POST
def api_logout(request):
    logout(request)
    return JsonResponse({
        'detail': 'Logged out successfully.',
        'csrfToken': get_token(request),
    })


@_require_auth
@require_http_methods(['GET', 'PATCH'])
def api_me(request):
    user = request.user
    if request.method == 'GET':
        return JsonResponse({'user': _serialize_user(user)})

    data = _parse_json_body(request)
    if data is None:
        return _json_error('Invalid JSON payload.', status=400)

    serializer = ProfileUpdateSerializer(
        user,
        data=data,
        partial=True,
        context={'request': request},
    )
    if not serializer.is_valid():
        return _json_error(
            'Profile update failed.',
            status=400,
            errors=serializer.errors,
        )

    password_changed = bool(serializer.validated_data.get('new_password'))
    user = serializer.save()
    if password_changed:
        update_session_auth_hash(request, user)

    return JsonResponse({
        'user': _serialize_user(user),
        'message': 'Profile updated successfully.',
    })


@_require_staff
@require_http_methods(['GET', 'POST'])
def api_users(request):
    if request.method == 'GET':
        search = request.GET.get('q', '').strip()
        users = User.objects.select_related('student_profile').order_by(
            '-is_superuser',
            '-is_staff',
            'username',
        )
        if search:
            users = users.filter(
                Q(username__icontains=search)
                | Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(student_profile__student_id__icontains=search)
            )
        return JsonResponse({'users': [_serialize_user(u) for u in users]})

    data = _parse_json_body(request)
    if data is None:
        return _json_error('Invalid JSON payload.', status=400)

    serializer = AdminUserCreateSerializer(data=data)
    if not serializer.is_valid():
        return _json_error(
            'Unable to create user.',
            status=400,
            errors=serializer.errors,
        )

    new_user = serializer.save()
    return JsonResponse(
        {'user': _serialize_user(new_user), 'message': 'User created successfully.'},
        status=201,
    )


@_require_staff
@require_http_methods(['PATCH', 'DELETE'])
def api_user_detail(request, user_id):
    target = get_object_or_404(User, pk=user_id)

    if request.method == 'DELETE':
        if target.pk == request.user.pk:
            return _json_error('You cannot delete your own active account.', status=400)
        if target.is_superuser and not request.user.is_superuser:
            return _json_error('Only superusers can delete another administrator.', status=403)
        target.delete()
        return JsonResponse({'detail': 'User deleted successfully.'})

    data = _parse_json_body(request)
    if data is None:
        return _json_error('Invalid JSON payload.', status=400)

    if target.is_superuser and not request.user.is_superuser:
        return _json_error('Only superusers can modify an administrator account.', status=403)

    serializer = AdminUserUpdateSerializer(
        target,
        data=data,
        partial=True,
        context={'request': request},
    )
    if not serializer.is_valid():
        return _json_error(
            'Unable to update user.',
            status=400,
            errors=serializer.errors,
        )

    password_changed = bool(serializer.validated_data.get('password'))
    target = serializer.save()
    if target.pk == request.user.pk and password_changed:
        update_session_auth_hash(request, target)

    return JsonResponse({
        'user': _serialize_user(target),
        'message': 'User updated successfully.',
    })


@_require_staff
@require_http_methods(['GET', 'POST'])
def api_items(request):
    if request.method == 'GET':
        all_items = Item.objects.prefetch_related('claims')
        items = all_items

        status = request.GET.get('status', '').strip()
        department = request.GET.get('department', '').strip()
        location = request.GET.get('location', '').strip()
        sort = request.GET.get('sort', 'date_desc').strip()
        search = request.GET.get('q', '').strip()

        if status:
            items = items.with_status(status)
        if department:
            items = items.filter(department__iexact=department)
        if location:
            items = items.filter(location_found__iexact=location)
        if search:
            items = items.filter(
                Q(item_name__icontains=search)
                | Q(item_description__icontains=search)
                | Q(finder_name__icontains=search)
                | Q(claims__claimant_name__icontains=search)
                | Q(claims__claimant_id_number__icontains=search)
                | Q(location_found__icontains=search)
                | Q(department__icontains=search)
            ).distinct()

        sort_options = {
            'date_desc': '-date_received',
            'date_asc': 'date_received',
            'location_asc': 'location_found',
            'location_desc': '-location_found',
            'department_asc': 'department',
            'department_desc': '-department',
            'name_asc': 'item_name',
            'name_desc': '-item_name',
        }
        items = items.order_by(sort_options.get(sort, '-date_received'), '-pk')

        departments = sorted(
            {
                dept.strip()
                for dept in all_items.values_list('department', flat=True)
                if dept and dept.strip()
            },
            key=str.lower,
        )
        locations = sorted(
            {
                loc.strip()
                for loc in all_items.values_list('location_found', flat=True)
                if loc and loc.strip()
            },
            key=str.lower,
        )

        total_count = all_items.count()
        claimed_count = all_items.with_status('Claimed').count()
        unclaimed_count = all_items.with_status('Unclaimed').count()

        return JsonResponse({
            'items': [_serialize_item(item, request) for item in items],
            'departments': departments,
            'locations': locations,
            'status_choices': [choice[0] for choice in Item.STATUS_CHOICES],
            'counts': {
                'total': total_count,
                'unclaimed': unclaimed_count,
                'claimed': claimed_count,
            },
        })

    data, files, parse_error = _parse_multipart_or_json(request)
    if parse_error:
        return _json_error(parse_error, status=400)

    form_data = data.copy() if hasattr(data, 'copy') else dict(data)
    if not form_data.get('date_received'):
        form_data['date_received'] = timezone.localdate().isoformat()

    form_data.update(files)
    serializer = ItemIntakeSerializer(data=form_data)
    if serializer.is_valid():
        item = serializer.save()
        return JsonResponse(
            {
                'item': _serialize_item(item, request),
                'message': 'Lost item added successfully.',
            },
            status=201,
        )

    return _json_error(
        'Please correct the highlighted fields.',
        status=400,
        errors=serializer.errors,
    )


@_require_staff
@require_http_methods(['GET', 'PATCH', 'DELETE'])
def api_item_detail(request, item_id):
    item = get_object_or_404(Item.objects.prefetch_related('claims'), pk=item_id)

    if request.method == 'GET':
        return JsonResponse({'item': _serialize_item(item, request)})

    if request.method == 'DELETE':
        if Claim.objects.filter(item=item, student__isnull=False).exists():
            return _json_error(
                'Items with student claim records cannot be deleted.',
                status=409,
            )
        Claim.objects.filter(item=item, student__isnull=True).delete()
        item.delete()
        return JsonResponse({'detail': 'Item deleted successfully.'})

    data, files, parse_error = _parse_multipart_or_json(request)
    if parse_error:
        return _json_error(parse_error, status=400)

    data = data.copy()
    data.update(files)
    serializer = ItemIntakeSerializer(item, data=data, partial=True)
    if serializer.is_valid():
        updated = serializer.save()
        return JsonResponse({
            'item': _serialize_item(updated, request),
            'message': 'Item record updated successfully.',
        })

    return _json_error(
        'Please correct the highlighted fields.',
        status=400,
        errors=serializer.errors,
    )


@_require_staff
@require_POST
def api_process_claim(request, item_id):
    item = get_object_or_404(Item.objects.prefetch_related('claims'), pk=item_id)
    data, files, parse_error = _parse_multipart_or_json(request)
    if parse_error:
        return _json_error(parse_error, status=400)

    data = data.copy()
    data.update(files)
    serializer = ClaimProcessingSerializer(
        data=data,
        context={'item': item},
        partial=True,
    )
    if serializer.is_valid():
        form_data = claim_form_initial(item)
        form_data.update(serializer.validated_data)
        if form_data.pop('clear_claimant_photo', False):
            form_data['claimant_photo'] = False
        save_staff_claim(item, form_data, request.user)
        return JsonResponse({
            'item': _serialize_item(item, request),
            'message': 'Claim record updated.',
        })

    return _json_error(
        'Claim verification failed.',
        status=400,
        errors=serializer.errors,
    )


@_require_staff
@require_GET
def api_analytics(request):
    items = list(
        Item.objects.prefetch_related('claims').order_by('-date_received', '-pk')
    )
    total = len(items)
    claimed_items = [item for item in items if item.status == 'Claimed']
    unclaimed_items = [item for item in items if item.status == 'Unclaimed']

    claimed_count = len(claimed_items)
    unclaimed_count = len(unclaimed_items)
    claim_rate = round((claimed_count / total) * 100, 1) if total else 0.0
    verified_claims = sum(1 for item in items if item.ownership_verified)
    consent_count = sum(1 for item in items if item.consent_given)
    consent_rate = round((consent_count / total) * 100, 1) if total else 0.0
    with_photos = sum(1 for item in items if bool(item.finder_photo))

    turnaround_days = [
        max((item.date_claimed - item.date_received).days, 0)
        for item in claimed_items
        if item.date_claimed and item.date_received
    ]
    avg_days_to_claim = (
        round(sum(turnaround_days) / len(turnaround_days), 1) if turnaround_days else None
    )

    dept_stats = defaultdict(lambda: {'department': '', 'total': 0, 'unclaimed': 0, 'claimed': 0})
    loc_stats = defaultdict(lambda: {'location': '', 'total': 0, 'unclaimed': 0, 'claimed': 0})
    monthly_stats = defaultdict(lambda: {'month': '', 'received': 0, 'claimed': 0})

    for item in items:
        dept_label = (item.department or 'Unspecified').strip()
        dept_key = dept_label.lower()
        if not dept_stats[dept_key]['department']:
            dept_stats[dept_key]['department'] = dept_label
        dept_stats[dept_key]['total'] += 1
        if item.status == 'Claimed':
            dept_stats[dept_key]['claimed'] += 1
        else:
            dept_stats[dept_key]['unclaimed'] += 1

        loc_label = (item.location_found or 'Unspecified').strip()
        loc_key = loc_label.lower()
        if not loc_stats[loc_key]['location']:
            loc_stats[loc_key]['location'] = loc_label
        loc_stats[loc_key]['total'] += 1
        if item.status == 'Claimed':
            loc_stats[loc_key]['claimed'] += 1
        else:
            loc_stats[loc_key]['unclaimed'] += 1

        if item.date_received:
            rec_month = item.date_received.strftime('%Y-%m')
            monthly_stats[rec_month]['month'] = rec_month
            monthly_stats[rec_month]['received'] += 1
        if item.date_claimed:
            claim_month = item.date_claimed.strftime('%Y-%m')
            monthly_stats[claim_month]['month'] = claim_month
            monthly_stats[claim_month]['claimed'] += 1

    by_department = sorted(dept_stats.values(), key=lambda row: (-row['total'], row['department']))
    by_location = sorted(loc_stats.values(), key=lambda row: (-row['total'], row['location']))
    monthly_trend = sorted(monthly_stats.values(), key=lambda row: row['month'])

    payload = {
        'summary': {
            'total_items': total,
            'unclaimed_items': unclaimed_count,
            'claimed_items': claimed_count,
            'claim_rate': claim_rate,
            'verified_claims': verified_claims,
            'consent_rate': consent_rate,
            'items_with_photos': with_photos,
            'avg_days_to_claim': avg_days_to_claim,
        },
        'by_department': by_department,
        'by_location': by_location,
        'monthly_trend': monthly_trend,
        'recent_activity': items[:8],
    }
    return JsonResponse(
        AnalyticsResponseSerializer(
            payload,
            context={'request': request},
        ).data
    )


@_require_staff
@require_GET
def api_notifications(request):
    today = timezone.localdate()
    stale_cutoff = today - timedelta(days=7)

    items = Item.objects.prefetch_related('claims').order_by('-date_received', '-pk')
    notifications = []

    for item in items:
        if item.status == 'Unclaimed':
            is_stale = bool(item.date_received and item.date_received <= stale_cutoff)
            days_open = (today - item.date_received).days if item.date_received else 0
            notifications.append({
                'id': f'unclaimed-{item.pk}',
                'item_id': item.pk,
                'item_name': item.item_name,
                'type': 'overdue' if is_stale else 'intake',
                'title': (
                    f'Pending pickup ({days_open}d): {item.item_name}'
                    if is_stale
                    else f'New lost item logged: {item.item_name}'
                ),
                'description': f'Found at {item.location_found} by {item.finder_name} ({item.department}).',
                'date': item.date_received.isoformat() if item.date_received else None,
                'status': item.status,
            })
        else:
            notifications.append({
                'id': f'claimed-{item.pk}',
                'item_id': item.pk,
                'item_name': item.item_name,
                'type': 'claimed',
                'title': f'Claim verified: {item.item_name}',
                'description': (
                    f'Claimed by {item.claimant_name or "Claimant"}'
                    f'{f" (ID {item.claimant_id_number})" if item.claimant_id_number else ""}.'
                ),
                'date': (item.date_claimed or item.date_received).isoformat()
                if (item.date_claimed or item.date_received)
                else None,
                'status': item.status,
            })

    return JsonResponse({
        'notifications': StaffNotificationSerializer(
            notifications[:25],
            many=True,
        ).data,
        'unread_count': sum(1 for n in notifications if n['type'] in {'overdue', 'intake'}),
    })
