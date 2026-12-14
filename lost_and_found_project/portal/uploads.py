from django.conf import settings
from django.core.exceptions import SuspiciousOperation
from django.core.files.uploadhandler import FileUploadHandler


class LimitedUploadSizeHandler(FileUploadHandler):
    def __init__(self, request=None):
        super().__init__(request)
        self.request_file_size = 0
        self.current_file_size = 0

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        self.current_file_size = 0
        if self.content_length and self.content_length > settings.MAX_IMAGE_UPLOAD_SIZE:
            raise SuspiciousOperation('Uploaded files must be 5 MB or smaller.')

    def receive_data_chunk(self, raw_data, start):
        self.current_file_size = start + len(raw_data)
        self.request_file_size += len(raw_data)
        if self.current_file_size > settings.MAX_IMAGE_UPLOAD_SIZE:
            raise SuspiciousOperation('Uploaded files must be 5 MB or smaller.')
        if self.request_file_size > settings.MAX_REQUEST_UPLOAD_SIZE:
            raise SuspiciousOperation('Total uploaded files must be 10 MB or smaller.')
        return raw_data

    def file_complete(self, file_size):
        return None
