from functools import wraps

from django.http import HttpResponse


def modal_form(view):
    """Let a page form also work inside the modal: HTMX needs HX-Redirect, not a 302."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        if request.headers.get("HX-Request") and response.status_code == 302:
            done = HttpResponse(status=204)
            done["HX-Redirect"] = response["Location"]
            return done
        return response
    return wrapped
