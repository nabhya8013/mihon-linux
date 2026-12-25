"""Windows credential backend behavior without requiring Windows."""
from unittest.mock import MagicMock, patch

from mihon.core.tracking.credentials import CredentialStore, Token, SETTING_PREFIX


class Settings:
    def __init__(self):
        self.values = {}

    def get_setting(self, key, default=""):
        return self.values.get(key, default)

    def set_setting(self, key, value):
        self.values[key] = value


def test_windows_keyring_roundtrip():
    db = Settings()
    vault = MagicMock()
    vault.get_password.return_value = Token("access").to_json()
    with patch("mihon.core.tracking.credentials.sys.platform", "win32"), patch(
        "mihon.core.tracking.credentials._load_windows_keyring", return_value=vault
    ):
        store = CredentialStore(db)
        assert store.uses_keyring
        store.set_token("anilist", Token("access"))
        vault.set_password.assert_called_once()
        assert db.get_setting(SETTING_PREFIX + "anilist") == ""
        fresh = CredentialStore(db)
        assert fresh.get_token("anilist").access_token == "access"
        fresh.clear("anilist")
        vault.delete_password.assert_called_once()


def test_windows_vault_failure_uses_existing_fallback():
    db = Settings()
    vault = MagicMock()
    vault.set_password.side_effect = RuntimeError("vault locked")
    vault.get_password.return_value = None
    with patch("mihon.core.tracking.credentials.sys.platform", "win32"), patch(
        "mihon.core.tracking.credentials._load_windows_keyring", return_value=vault
    ):
        CredentialStore(db).set_token("anilist", Token("access"))
        assert CredentialStore(db).get_token("anilist").access_token == "access"
