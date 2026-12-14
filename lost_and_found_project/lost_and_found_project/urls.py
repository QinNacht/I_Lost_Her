"""
URL configuration for lost_and_found_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.urls import include, path, re_path
from django.conf import settings
from django.views.static import serve
from portal import views
from portal.student_api_views import claim_slip


@staff_member_required
def serve_staff_media(request, path, folder):
    return serve(
        request,
        path,
        document_root=settings.MEDIA_ROOT / folder,
    )


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.dashboard, name='dashboard'),
    path('items/add/', views.add_item, name='add_item'),
    path('items/<int:item_id>/', views.item_detail, name='item_detail'),
    path('items/<int:item_id>/process/', views.process_claim, name='process_claim'),
    path('claims/<int:claim_id>/slip/', claim_slip, name='claim_slip'),
    path('api/', include('portal.api_urls')),
]

if not settings.IS_PRODUCTION:
    urlpatterns += [
        re_path(
            r'^media/finder_photos/(?P<path>.*)$',
            serve_staff_media,
            {'folder': 'finder_photos'},
        ),
        re_path(
            r'^media/claimant_photos/(?P<path>.*)$',
            serve_staff_media,
            {'folder': 'claimant_photos'},
        ),
    ]
