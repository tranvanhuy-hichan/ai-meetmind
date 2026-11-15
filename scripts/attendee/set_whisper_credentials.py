"""Run inside Attendee after create_api_key.py. This is a local service token, not an OpenAI key."""
import os

from accounts.models import User
from bots.models import Credentials, Project

user = User.objects.get(email="meetmind@localhost")
project = Project.objects.filter(organization=user.organization).first()
credential, _ = Credentials.objects.get_or_create(project=project, credential_type=Credentials.CredentialTypes.OPENAI)
credential.set_credentials({"api_key": os.environ["WHISPER_API_KEY"]})
print("OK: local Whisper credentials saved")
