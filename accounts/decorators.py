from functools import wraps

from django.core.exceptions import PermissionDenied


def role_required(role):
    """Allow only users with this role; everyone else gets a 403 page.

    Logged-out visitors never get this far: LoginRequiredMiddleware
    sends them to the login page first.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.user.role != role:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
