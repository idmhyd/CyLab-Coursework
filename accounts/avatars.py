"""Bounded in-memory image uploads; only a small re-encoded JPEG is stored."""

import warnings
from io import BytesIO

from django.core.exceptions import RequestDataTooBig, SuspiciousOperation, ValidationError
from django.core.files.uploadhandler import MemoryFileUploadHandler
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_AVATAR_BYTES = 2 * 1024 * 1024
MAX_MULTIPART_BYTES = MAX_AVATAR_BYTES + 65536


class AvatarUploadHandler(MemoryFileUploadHandler):
    def handle_raw_input(self, input_data, meta, content_length, boundary, encoding=None):
        if content_length is None or content_length > MAX_MULTIPART_BYTES:
            raise RequestDataTooBig("Profile uploads are limited to 2 MB plus form fields.")
        return super().handle_raw_input(input_data, meta, content_length, boundary, encoding)

    def new_file(self, *args, **kwargs):
        match = self.request.resolver_match
        if not match or match.view_name != "accounts:edit_profile":
            raise SuspiciousOperation("Files are accepted only by the profile editor.")
        return super().new_file(*args, **kwargs)

    def receive_data_chunk(self, raw_data, start):
        # Enforce the bound even if the request's Content-Length is inaccurate.
        if start + len(raw_data) > MAX_MULTIPART_BYTES:
            raise RequestDataTooBig("Profile upload is too large.")
        return super().receive_data_chunk(raw_data, start)


def normalise_avatar(upload):
    if upload.size > MAX_AVATAR_BYTES:
        raise ValidationError("Choose a photo no larger than 2 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(
                BytesIO(upload.read(MAX_AVATAR_BYTES + 1)), formats=("JPEG", "PNG")
            ) as image:
                if (
                    image.width > 4096
                    or image.height > 4096
                    or image.width * image.height > 16_000_000
                ):
                    raise ValidationError(
                        "Choose a photo up to 4096 pixels per side and 16 megapixels."
                    )
                if getattr(image, "is_animated", False):
                    raise ValidationError("Choose a still JPEG or PNG photo, not an animation.")
                image.load()
                oriented = ImageOps.exif_transpose(image)
                oriented.thumbnail((256, 256))
                # A fresh canvas drops EXIF/GPS, comments and any other source metadata.
                clean = Image.new("RGB", oriented.size)
                clean.paste(oriented.convert("RGB"))
                output = BytesIO()
                clean.save(output, format="JPEG", quality=85)
                return output.getvalue()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ValidationError("Choose a valid, undamaged JPEG or PNG photo.") from exc
