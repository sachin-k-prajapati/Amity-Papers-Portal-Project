"""Bounded PDF inspection shared by upload and document ingestion."""

import hashlib
from pathlib import PurePath

from django.conf import settings
from django.core.exceptions import ValidationError
from pypdf import PdfReader


def inspect_pdf(stream, filename=None):
    if filename and PurePath(filename).suffix.lower() != '.pdf':
        raise ValidationError('Upload a PDF file.')
    stream.seek(0)
    if not stream.read(5).startswith(b'%PDF-'):
        raise ValidationError('Invalid PDF signature.')
    digest = hashlib.sha256()
    size = 0
    stream.seek(0)
    while block := stream.read(65536):
        size += len(block)
        if size > settings.MAX_PDF_BYTES:
            raise ValidationError('PDF exceeds the maximum file size.')
        digest.update(block)
    stream.seek(0)
    try:
        reader = PdfReader(stream)
        if reader.is_encrypted:
            raise ValidationError('Encrypted PDFs are not supported.')
        pages = len(reader.pages)
        if not 1 <= pages <= settings.MAX_PDF_PAGES:
            raise ValidationError('PDF page count is outside the allowed range.')
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError('The PDF could not be parsed.') from exc
    finally:
        stream.seek(0)
    return digest.hexdigest(), size, pages
