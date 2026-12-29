"""The throwaway Studio's settings: the dev site's, except that signing in asks the throwaway LMS, not the running one."""

from cms.envs.tutor.development import *  # pylint: disable=wildcard-import,unused-wildcard-import

SOCIAL_AUTH_EDX_OAUTH2_URL_ROOT = "http://e2e-lms:8000"
