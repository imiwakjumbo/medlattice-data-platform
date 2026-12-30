import pytest

from app.auth.passwords import hash_password, verify_password


def test_hash_round_trip_and_uniqueness():
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")
    assert first != second, "salts must differ"
    assert verify_password("correct horse battery staple", first)
    assert not verify_password("wrong password entirely", first)


def test_hash_format_records_parameters():
    parts = hash_password("another long passphrase").split("$")
    assert parts[:4] == ["scrypt", "16384", "8", "1"]


def test_weak_passwords_are_rejected():
    with pytest.raises(ValueError):
        hash_password("short")


@pytest.mark.parametrize("stored", ["", "plain$abc", "scrypt$1$1$1$bad$bad", "scrypt$a$b$c$d$e"])
def test_malformed_hashes_never_verify(stored):
    assert verify_password("anything at all", stored) is False
