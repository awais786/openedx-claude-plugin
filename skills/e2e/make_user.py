"""Run in a server's Django shell: make an e2e test user, with the profile every Open edX user has.

Reads E2E_USER, E2E_PASSWORD and E2E_STAFF ("1" for staff) from the environment. Prints "USER <id>".
"""

import os

from common.djangoapps.student.models import UserProfile
from django.contrib.auth import get_user_model

name, password = os.environ["E2E_USER"], os.environ["E2E_PASSWORD"]
assert name.startswith("e2e-"), "e2e users must start with e2e-"
user, _ = get_user_model().objects.get_or_create(
    username=name, defaults={"email": f"{name}@example.com", "is_active": True}
)
user.is_staff = user.is_superuser = os.environ.get("E2E_STAFF") == "1"
user.set_password(password)
user.save()
UserProfile.objects.get_or_create(user=user, defaults={"name": name})
print("USER", user.pk)
