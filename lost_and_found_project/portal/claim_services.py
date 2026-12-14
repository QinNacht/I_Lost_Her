from django.utils import timezone

from .models import Claim


def claim_form_initial(item):
    claim = item.latest_claim
    initial = {
        'status': item.status,
        'ownership_verified': item.ownership_verified,
        'claimant_name': '',
        'claimant_id_number': '',
        'claimant_year_section': '',
        'claimant_department': '',
        'claimant_photo': None,
        'claimant_description': '',
    }
    if claim:
        for field in (
            'claimant_name',
            'claimant_id_number',
            'claimant_year_section',
            'claimant_department',
            'claimant_photo',
            'claimant_description',
        ):
            initial[field] = getattr(claim, field)
    return initial


def save_staff_claim(item, cleaned_data, user):
    claim = item.latest_claim
    if claim is None or claim.status in {'declined', 'withdrawn', 'legacy', 'reversed'}:
        claim = Claim(item=item)

    for field in (
        'claimant_name',
        'claimant_id_number',
        'claimant_year_section',
        'claimant_department',
        'claimant_description',
        'ownership_verified',
    ):
        setattr(claim, field, cleaned_data[field])

    photo = cleaned_data.get('claimant_photo')
    if photo is False:
        claim.claimant_photo = None
    elif photo:
        claim.claimant_photo = photo

    if cleaned_data['status'] == 'Claimed':
        claim.status = 'approved'
        claim.date_claimed = timezone.localdate()
        claim.reviewed_by = user
        claim.reviewed_at = timezone.now()
    elif claim.student_id:
        claim.status = 'declined'
        claim.signature_data = None
        claim.signature_format = ''
    elif claim.status == 'approved':
        claim.status = 'reversed'
        claim.date_claimed = None
    else:
        claim.status = 'legacy'
        claim.date_claimed = None

    claim.save()
    item.__dict__.pop('latest_claim', None)
    getattr(item, '_prefetched_objects_cache', {}).pop('claims', None)
    return claim
