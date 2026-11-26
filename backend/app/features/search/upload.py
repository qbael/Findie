"""Bounded in-memory multipart parsing; UploadFile would spool originals to disk."""

from email import policy
from email.parser import BytesParser
from backend.app.features.images.privacy import MAX_BYTES, MIME_FORMATS
from backend.app.shared.errors import ApiError

MAX_BATCH = 3 * MAX_BYTES + 65536


async def read_body(request, maximum=MAX_BYTES):
    declared = request.headers.get("content-length")
    if declared:
        try:
            length = int(declared)
        except ValueError:
            raise ApiError(400, "Invalid Content-Length.") from None
        if length < 0:
            raise ApiError(400, "Invalid Content-Length.")
        if length > maximum:
            raise ApiError(413, "Image upload is too large.")
    result = bytearray()
    async for chunk in request.stream():
        if len(result) + len(chunk) > maximum:
            result.clear()
            raise ApiError(413, "Image upload is too large.")
        result.extend(chunk)
    if not result:
        raise ApiError(400, "Upload an image or description.")
    return result


def multipart(body, content_type, *, require_images=False):
    if (
        not content_type
        or not content_type.isascii()
        or len(content_type) > 512
        or "\r" in content_type
        or "\n" in content_type
    ):
        raise ApiError(415, "Use multipart/form-data.")
    if len(body) > MAX_BATCH:
        raise ApiError(413, "Search upload exceeds 30 MiB plus headers.")
    message = BytesParser(policy=policy.default).parsebytes(
        ("Content-Type: " + content_type + "\r\nMIME-Version: 1.0\r\n\r\n").encode(
            "ascii"
        )
        + body
    )
    boundary = message.get_boundary()
    if message.get_content_type() != "multipart/form-data":
        raise ApiError(415, "Use multipart/form-data.")
    if (
        not boundary
        or len(boundary) > 128
        or not message.is_multipart()
        or message.defects
    ):
        raise ApiError(400, "Invalid multipart input.")
    images = []
    text = None
    seen_text = False
    for part in message.iter_parts():
        if part.is_multipart() or part.defects or len(part.items()) > 16:
            raise ApiError(400, "Invalid multipart field.")
        name = part.get_param("name", header="content-disposition")
        value = part.get_payload(decode=True)
        if part.get_content_disposition() != "form-data" or value is None:
            raise ApiError(400, "Invalid multipart field.")
        if name == "images" and part.get_filename() is not None:
            mime = part.get_content_type()
            if mime not in MIME_FORMATS:
                raise ApiError(415, "Use JPEG, PNG or WebP search images.")
            if len(images) >= 3 or not value or len(value) > MAX_BYTES:
                raise ApiError(400, "Upload one to three images, each up to 10 MiB.")
            images.append((value, mime))
        elif name == "text" and part.get_filename() is None and not seen_text:
            seen_text = True
            try:
                text = value.decode("utf-8").strip() or None
            except UnicodeDecodeError:
                raise ApiError(400, "Invalid UTF-8 search text.") from None
            if len(value) > 8000 or text and len(text) > 2000:
                raise ApiError(400, "Search text exceeds 2000 characters.")
        else:
            raise ApiError(400, "Use only images and one optional text field.")
    if not images and (require_images or not text):
        raise ApiError(400, "Enter a description or upload one to three images.")
    return text, images
