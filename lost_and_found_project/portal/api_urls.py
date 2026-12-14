from django.urls import path

from . import api_views, student_api_views

urlpatterns = [
    path('auth/csrf/', api_views.api_csrf, name='api_csrf'),
    path('auth/login/', api_views.api_login, name='api_login'),
    path('auth/register/', api_views.api_register, name='api_register'),
    path('auth/logout/', api_views.api_logout, name='api_logout'),
    path('auth/me/', api_views.api_me, name='api_me'),
    path('users/', api_views.api_users, name='api_users'),
    path('users/<int:user_id>/', api_views.api_user_detail, name='api_user_detail'),
    path('items/', api_views.api_items, name='api_items'),
    path('items/<int:item_id>/', api_views.api_item_detail, name='api_item_detail'),
    path('items/<int:item_id>/process-claim/', api_views.api_process_claim, name='api_process_claim'),
    path('analytics/', api_views.api_analytics, name='api_analytics'),
    path('notifications/', api_views.api_notifications, name='api_notifications'),
    path(
        'student/landing-items/',
        student_api_views.api_student_landing_items,
        name='api_student_landing_items',
    ),
    path(
        'student/dashboard/',
        student_api_views.api_student_dashboard,
        name='api_student_dashboard',
    ),
    path(
        'student/items/',
        student_api_views.api_student_items,
        name='api_student_items',
    ),
    path(
        'student/items/<int:item_id>/',
        student_api_views.api_student_item_detail,
        name='api_student_item_detail',
    ),
    path(
        'student/items/<int:item_id>/claims/',
        student_api_views.api_student_item_claims,
        name='api_student_item_claims',
    ),
    path(
        'student/claims/',
        student_api_views.api_student_claims,
        name='api_student_claims',
    ),
    path(
        'student/claims/<int:claim_id>/withdraw/',
        student_api_views.api_student_withdraw_claim,
        name='api_student_withdraw_claim',
    ),
    path(
        'student/notifications/',
        student_api_views.api_student_notifications,
        name='api_student_notifications',
    ),
    path(
        'student/notifications/<int:notification_id>/',
        student_api_views.api_student_notification_detail,
        name='api_student_notification_detail',
    ),
    path(
        'claims/',
        student_api_views.api_staff_claims,
        name='api_staff_claims',
    ),
    path(
        'claims/<int:claim_id>/review/',
        student_api_views.api_staff_review_claim,
        name='api_staff_review_claim',
    ),
]
