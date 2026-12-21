"""Use authenticated Cloudinary assets for new PDFs; keep legacy keys readable."""

import tempfile
from pathlib import PurePosixPath
from uuid import uuid4

import cloudinary.uploader
import cloudinary.utils
import requests
from cloudinary_storage.storage import MediaCloudinaryStorage
from django.conf import settings
from django.core.files import File
from django.core.files.storage import FileSystemStorage, Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible


def paper_upload_path(instance, filename):
    return f'protected/papers/{uuid4().hex}.pdf'


def icon_storage():
    return MediaCloudinaryStorage() if settings.USE_CLOUDINARY else FileSystemStorage()


@deconstructible
class PaperStorage(Storage):
    def _local(self):
        return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT)

    def _remote_url(self, name):
        if name.startswith('protected/'):
            url, _ = cloudinary.utils.cloudinary_url(
                name, resource_type='raw', type='authenticated', sign_url=True, secure=True,
            )
            return url
        # Legacy database keys are full Cloudinary public IDs.
        return cloudinary.CloudinaryResource(name, default_resource_type='raw').url

    def _open(self, name, mode='rb'):
        if not settings.USE_CLOUDINARY:
            return self._local().open(name, mode)
        output = tempfile.SpooledTemporaryFile(max_size=1024 * 1024, mode='w+b')
        try:
            with requests.get(self._remote_url(name), stream=True, timeout=(5, 25), allow_redirects=False) as response:
                if response.status_code != 200:
                    raise OSError('Document unavailable from storage.')
                size = 0
                for block in response.iter_content(65536):
                    size += len(block)
                    if size > settings.MAX_PDF_BYTES:
                        raise OSError('Document exceeds the permitted size.')
                    output.write(block)
            output.seek(0)
            return File(output, name=PurePosixPath(name).name)
        except Exception:
            output.close()
            raise

    def _save(self, name, content):
        if not settings.USE_CLOUDINARY:
            return self._local().save(name, content)
        result = cloudinary.uploader.upload(
            content, public_id=name, resource_type='raw', type='authenticated', overwrite=False,
        )
        return result['public_id']

    def get_available_name(self, name, max_length=None):
        # Each newly generated protected key is unique. No network existence check is needed.
        if name.startswith('protected/'):
            return name
        return super().get_available_name(name, max_length)

    def url(self, name):
        # Admin links also go through Django's visibility check.
        return reverse('core:paper_by_key', kwargs={'key': name})

    def exists(self, name):
        if not settings.USE_CLOUDINARY:
            return self._local().exists(name)
        with requests.head(self._remote_url(name), timeout=(5, 10), allow_redirects=False) as response:
            if response.status_code == 404:
                return False
            response.raise_for_status()
            return response.status_code == 200

    def delete(self, name):
        if not settings.USE_CLOUDINARY:
            self._local().delete(name)
        elif name.startswith('protected/'):
            cloudinary.uploader.destroy(name, resource_type='raw', type='authenticated', invalidate=True)

    def size(self, name):
        if not settings.USE_CLOUDINARY:
            return self._local().size(name)
        with self.open(name) as document:
            document.seek(0, 2)
            return document.tell()
