from django.contrib import admin
from .models import Claim, Item

@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('item_name', 'finder_name', 'location_found', 'date_received', 'status')
    list_filter = ('date_received',)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('claims')


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ('item', 'student', 'status', 'submitted_at', 'date_claimed')
    list_filter = ('status', 'submitted_at')