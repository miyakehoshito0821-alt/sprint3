"""TC-005 AC-01-5: パスワードはハッシュで保存し、照合で元のパスワードだけが通る。"""

from app.security import hash_password, hash_token, new_session_token, verify_password


def test_tc005_stored_hash_is_not_the_plain_password_and_only_the_original_verifies() -> None:
    stored = hash_password("correct horse")
    assert stored != "correct horse"
    assert "correct horse" not in stored
    assert stored.startswith("$argon2id$")
    assert verify_password(stored, "correct horse")
    assert not verify_password(stored, "correct horsf")


def test_session_tokens_are_random_and_stored_only_as_a_hash() -> None:
    first, second = new_session_token(), new_session_token()
    assert first != second
    assert len(first) >= 43
    assert hash_token(first) == hash_token(first)
    assert hash_token(first) != first
