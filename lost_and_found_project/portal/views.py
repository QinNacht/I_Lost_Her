from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .claim_services import claim_form_initial, save_staff_claim
from .forms import ClaimProcessingForm, ItemIntakeForm
from .models import Item


@staff_member_required
def dashboard(request):
    items = Item.objects.prefetch_related('claims')

    status = request.GET.get('status')
    department = request.GET.get('department')
    location = request.GET.get('location')
    sort = request.GET.get('sort', 'date_desc')
    search = request.GET.get('q', '').strip()

    if status:
        items = items.with_status(status)
    if department:
        items = items.filter(department__iexact=department)
    if location:
        items = items.filter(location_found__icontains=location)
    if search:
        items = items.filter(
            Q(item_name__icontains=search)
            | Q(item_description__icontains=search)
            | Q(finder_name__icontains=search)
            | Q(claims__claimant_name__icontains=search)
        ).distinct()

    if department:
        items = items.filter(department__iexact=department)

    if location:
        items = items.filter(location_found__iexact=location)

    sort_options = {
        'date_desc': '-date_received',
        'date_asc': 'date_received',
        'location_asc': 'location_found',
        'location_desc': '-location_found',
        'department_asc': 'department',
        'department_desc': '-department',
    }
    items = items.order_by(sort_options.get(sort, '-date_received'), '-pk')

    return render(request, 'portal/dashboard.html', {
        'items': items,
        'departments': Item.objects.values_list('department', flat=True).distinct(),
        'locations': Item.objects.values_list('location_found', flat=True).distinct(),
        'status_choices': Item.STATUS_CHOICES,
        'active_page': 'dashboard',
        'filters': {
            'status': status,
            'department': department,
            'location': location,
            'sort': sort,
            'q': search,
        },
    })


@staff_member_required
def add_item(request):
    if request.method == 'POST':
        form = ItemIntakeForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save()
            messages.success(request, 'Lost item added successfully.')
            return redirect('item_detail', item_id=item.pk)
    else:
        form = ItemIntakeForm()

    return render(request, 'portal/add_item.html', {
        'form': form,
        'active_page': 'add_item',
    })


@staff_member_required
def item_detail(request, item_id):
    item = get_object_or_404(Item, pk=item_id)
    return render(request, 'portal/item_detail.html', {
        'item': item,
        'form': ClaimProcessingForm(initial=claim_form_initial(item)),
        'active_page': 'process_claim',
    })


@staff_member_required
def process_claim(request, item_id):
    if request.method != 'POST':
        return redirect('item_detail', item_id=item_id)

    item = get_object_or_404(Item, pk=item_id)
    form = ClaimProcessingForm(request.POST, request.FILES)
    if form.is_valid():
        save_staff_claim(item, form.cleaned_data, request.user)
        messages.success(request, 'Claim record updated.')
        return redirect('dashboard')

    return render(request, 'portal/item_detail.html', {
        'item': item,
        'form': form,
        'active_page': 'process_claim',
    })
