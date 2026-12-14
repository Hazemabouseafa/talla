from tempfile import TemporaryFile

from cryptography.fernet import InvalidToken
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email

from core.google import config, enabled, vault


class Command(BaseCommand):
    help = "Validate launch configuration and the persistent upload directory."

    def handle(self, **options):
        try:
            validate_email(settings.ADMIN_EMAIL)
        except ValidationError:
            raise CommandError("Invalid ADMIN_EMAIL.")
        if not enabled() and len(settings.SETUP_CODE) < 32:
            raise CommandError(
                "Set TALLA_SETUP_CODE (32+ characters) for first-time Google setup."
            )
        saved = config()
        if saved:
            try:
                vault().decrypt(bytes(saved.sealed))
            except InvalidToken:
                raise CommandError(
                    "Restore the original SECRET_KEY before starting this database."
                ) from None
        settings.MEDIA_ROOT.mkdir(exist_ok=True, parents=True)
        with TemporaryFile(dir=settings.MEDIA_ROOT) as f:
            f.write(b"OK")
            f.flush()
        self.stdout.write(
            "Storage ready. "
            + (
                "Google configured."
                if enabled()
                else "Complete Google setup at /setup/google/"
            )
        )
