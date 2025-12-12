"""OAuth2 utilities."""
from fastapi.security import OAuth2PasswordBearer

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def get_oauth2_scheme():
    """Get OAuth2 scheme."""
    return oauth2_scheme

