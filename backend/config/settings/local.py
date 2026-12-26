from .base import *  # noqa: F403
from .base import env

DEBUG = env.boolean("DJANGO_DEBUG", True)
