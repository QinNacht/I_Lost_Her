from django import forms
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile

from .models import Item


def _validate_image_size(image):
    if isinstance(image, UploadedFile) and image.size > settings.MAX_IMAGE_UPLOAD_SIZE:
        raise forms.ValidationError('Image files must be 5 MB or smaller.')
    return image


class ItemIntakeForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = [
            'finder_name',
            'department',
            'year_section',
            'item_name',
            'item_description',
            'location_found',
            'date_received',
            'consent_given',
            'finder_photo',
        ]
        widgets = {
            'finder_name': forms.TextInput(attrs={'placeholder': 'Finder name'}),
            'department': forms.TextInput(attrs={'placeholder': 'Department'}),
            'year_section': forms.TextInput(attrs={'placeholder': 'Year and section'}),
            'item_name': forms.TextInput(attrs={'placeholder': 'Item name'}),
            'item_description': forms.Textarea(attrs={'placeholder': 'Describe the item', 'rows': 4}),
            'location_found': forms.TextInput(attrs={'placeholder': 'Location found'}),
            'date_received': forms.DateInput(attrs={'type': 'date'}),
            'finder_photo': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
        }

    def clean_finder_photo(self):
        return _validate_image_size(self.cleaned_data.get('finder_photo'))


class ClaimProcessingForm(forms.Form):
    claimant_name = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'Claimant full name'}),
    )
    claimant_id_number = forms.CharField(
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={'placeholder': 'Student ID number'}),
    )
    claimant_year_section = forms.CharField(
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={'placeholder': 'Year and section'}),
    )
    claimant_department = forms.CharField(
        required=False,
        max_length=50,
        widget=forms.TextInput(attrs={'placeholder': 'Department'}),
    )
    claimant_photo = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*'}),
    )
    claimant_description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'placeholder': 'Describe the item as claimed',
            'rows': 3,
        }),
    )
    status = forms.ChoiceField(choices=Item.STATUS_CHOICES)
    ownership_verified = forms.BooleanField(required=False)

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('status') == 'Claimed':
            for field in (
                'claimant_name',
                'claimant_id_number',
                'claimant_year_section',
                'claimant_department',
                'claimant_description',
            ):
                if not cleaned_data.get(field):
                    self.add_error(field, 'This field is required to process a claim.')
            if not cleaned_data.get('ownership_verified'):
                self.add_error(
                    'ownership_verified',
                    'Verify ownership before marking this item as claimed.',
                )
        return cleaned_data

    def clean_claimant_photo(self):
        return _validate_image_size(self.cleaned_data.get('claimant_photo'))
