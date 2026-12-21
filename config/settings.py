"""Local and production configuration for AmiSangrah Intelligence."""

from pathlib import Path

import dj_database_url
from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
PRODUCTION = config('ENVIRONMENT', default='development') == 'production'
DEBUG = False if PRODUCTION else config('DEBUG', default=True, cast=bool)
SECRET_KEY = config('DJANGO_SECRET_KEY', default='' if PRODUCTION else 'local-development-only')
if PRODUCTION and len(SECRET_KEY) < 50:
    raise ImproperlyConfigured('Set a strong DJANGO_SECRET_KEY in production.')

ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='localhost,127.0.0.1', cast=Csv())
render_host = config('RENDER_EXTERNAL_HOSTNAME', default='')
if render_host and render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(render_host)
CSRF_TRUSTED_ORIGINS = config('CSRF_TRUSTED_ORIGINS', default='', cast=Csv())
if render_host:
    CSRF_TRUSTED_ORIGINS.append(f'https://{render_host}')

INSTALLED_APPS = [
    'django.contrib.admin', 'django.contrib.auth', 'django.contrib.contenttypes',
    'django.contrib.sessions', 'django.contrib.messages', 'django.contrib.staticfiles',
    'core', 'cloudinary_storage', 'cloudinary',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [BASE_DIR / 'templates'], 'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
        'core.context_processors.current_year',
    ]},
}]
WSGI_APPLICATION = 'config.wsgi.application'

database_url = config('DATABASE_URL', default='' if PRODUCTION else f'sqlite:///{BASE_DIR / "db.sqlite3"}')
if not database_url:
    raise ImproperlyConfigured('Set DATABASE_URL in production.')
DATABASES = {'default': dj_database_url.parse(database_url, conn_max_age=0, conn_health_checks=True)}
if PRODUCTION and DATABASES['default']['ENGINE'] != 'django.db.backends.postgresql':
    raise ImproperlyConfigured('Production requires PostgreSQL.')
if PRODUCTION:
    DATABASES['default'].setdefault('OPTIONS', {}).setdefault('sslmode', 'require')

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': f'django.contrib.auth.password_validation.{name}'} for name in (
        'UserAttributeSimilarityValidator', 'MinimumLengthValidator',
        'CommonPasswordValidator', 'NumericPasswordValidator',
    )
]
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': config('CLOUDINARY_CLOUD_NAME', default=''),
    'API_KEY': config('CLOUDINARY_API_KEY', default=''),
    'API_SECRET': config('CLOUDINARY_API_SECRET', default=''),
    'SECURE': True,
}
USE_CLOUDINARY = config('USE_CLOUDINARY', default=PRODUCTION or all(CLOUDINARY_STORAGE[key] for key in ('CLOUD_NAME', 'API_KEY', 'API_SECRET')), cast=bool)
if USE_CLOUDINARY and not all(CLOUDINARY_STORAGE[key] for key in ('CLOUD_NAME', 'API_KEY', 'API_SECRET')):
    raise ImproperlyConfigured('Cloudinary storage requires all three credentials.')
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}
if DEBUG:
    STORAGES['staticfiles']['BACKEND'] = 'django.contrib.staticfiles.storage.StaticFilesStorage'

MAX_PDF_BYTES = config('MAX_PDF_BYTES', default=10 * 1024 * 1024, cast=int)
MAX_PDF_PAGES = config('MAX_PDF_PAGES', default=200, cast=int)
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 20

if PRODUCTION:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = config('SECURE_HSTS_SECONDS', default=3600, cast=int)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = config('SECURE_HSTS_INCLUDE_SUBDOMAINS', default=False, cast=bool)
    SECURE_HSTS_PRELOAD = config('SECURE_HSTS_PRELOAD', default=False, cast=bool)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='webmaster@localhost')
ADMIN_EMAIL = config('ADMIN_EMAIL', default='')
EMAIL_BACKEND = config('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend')

AI_PROVIDER = config('AI_PROVIDER', default='disabled')
AI_FALLBACK_PROVIDER = config('AI_FALLBACK_PROVIDER', default='disabled')
AI_EMBEDDING_PROVIDER = config('AI_EMBEDDING_PROVIDER', default='disabled')
CLOUDFLARE_ACCOUNT_ID = config('CLOUDFLARE_ACCOUNT_ID', default='')
CLOUDFLARE_AI_TOKEN = config('CLOUDFLARE_AI_TOKEN', default='')
CLOUDFLARE_GENERATION_MODEL = config('CLOUDFLARE_GENERATION_MODEL', default='@cf/google/gemma-4-26b-a4b-it')
CLOUDFLARE_EMBEDDING_MODEL = config('CLOUDFLARE_EMBEDDING_MODEL', default='@cf/baai/bge-small-en-v1.5')
GROQ_API_KEY = config('GROQ_API_KEY', default='')
GROQ_MODEL = config('GROQ_MODEL', default='openai/gpt-oss-20b')
AI_REQUESTS_PER_DAY = config('AI_REQUESTS_PER_DAY', default=100, cast=int)
AI_REQUESTS_PER_SESSION = config('AI_REQUESTS_PER_SESSION', default=20, cast=int)
AI_TIMEOUT_SECONDS = config('AI_TIMEOUT_SECONDS', default=20, cast=int)

LOGGING = {
    'version': 1, 'disable_existing_loggers': False,
    'formatters': {'standard': {'format': '[{levelname}] {asctime} {name}: {message}', 'style': '{'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'standard'}},
    'root': {'handlers': ['console'], 'level': 'INFO' if PRODUCTION else 'WARNING'},
}
