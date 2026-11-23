from django.utils.cache import patch_cache_control

from .context_processors import should_noindex


def response_headers(get_response):
    def middleware(request):
        response = get_response(request)
        # Admin has its own inline scripts/styles; scope this strict policy to
        # the coursework application instead of weakening it everywhere.
        if not request.path.startswith("/admin/"):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self'; font-src 'self'; connect-src 'self'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            )
        if response.status_code >= 400 or should_noindex(request):
            response["X-Robots-Tag"] = "noindex, nofollow"
        if (
            response.status_code >= 400
            or request.user.is_authenticated
            or request.path.startswith(("/accounts/", "/progress/"))
        ):
            patch_cache_control(response, private=True, no_store=True)
        return response

    return middleware
