from __future__ import annotations

from pathlib import Path

import pytest

from consent_signup.accounts import Account
from consent_signup.browser.pages import PageSignal, PageState, classify
from consent_signup.failures import lookup
from consent_signup.redact import mask_address
from consent_signup.signup_email import (
    DEFAULT_MAX_ATTEMPTS,
    E_EMAIL_IN_USE,
    E_VAULT_EXHAUSTED,
    REGISTERED,
    Attempt,
    EmailInUseError,
    EmailQueueEmpty,
    EmailStep,
    Rotation,
)
from consent_signup.vault import EmailVault

SIGNUP_URL = "https://example.test/signup"


def make_vault(tmp_path: Path, *addresses: str) -> EmailVault:
    source = tmp_path / "emails.txt"
    source.write_text("\n".join(addresses) + "\n", encoding="utf-8")
    return EmailVault(source)


class FakeForm:
    """The page, reduced to the one call the step is allowed to make."""

    url = SIGNUP_URL

    def __init__(self, *states: PageState) -> None:
        self.states = list(states)
        self.calls: list[str] = []
        self.urls: list[str] = []

    def submit_email(self, address: str) -> PageState:
        self.calls.append(address)
        self.urls.append(self.url)
        if not self.states:
            return PageState.VERIFY_CODE
        return self.states.pop(0)


def account(*, email: str = "", alias: str = "", status: str = "confirmed") -> Account:
    return Account(
        account_id="acc-1",
        platform="example",
        username="someone",
        email=email,
        alias_used=alias,
        status=status,
    )


# ---------------------------------------------------------------- the happy path


def test_the_first_address_passes_and_stays_reserved(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test")
    form = FakeForm(PageState.VERIFY_CODE)

    result = EmailStep(vault).run(form)

    assert result.address == "one@example.test"
    assert result.state is PageState.VERIFY_CODE
    assert result.collisions == 0
    assert len(result.attempts) == 1
    assert vault.status("one@example.test") == "reserved"
    assert form.calls == ["one@example.test"]


def test_a_collision_costs_one_address_and_the_step_continues(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test")
    form = FakeForm(PageState.EMAIL_IN_USE, PageState.VERIFY_CODE)

    result = EmailStep(vault).run(form)

    assert result.address == "two@example.test"
    assert result.collisions == 1
    assert [attempt.state for attempt in result.attempts] == [
        PageState.EMAIL_IN_USE,
        PageState.VERIFY_CODE,
    ]
    assert form.calls == ["one@example.test", "two@example.test"]
    assert vault.status("one@example.test") == "failed"
    assert vault.entries["one@example.test"].reason == REGISTERED
    assert vault.status("two@example.test") == "reserved"


def test_a_second_collision_also_costs_only_one_address(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test", "three@example.test")
    form = FakeForm(
        PageState.EMAIL_IN_USE,
        PageState.EMAIL_IN_USE,
        PageState.VERIFY_CODE,
    )

    result = EmailStep(vault).run(form)

    assert result.address == "three@example.test"
    assert result.collisions == 2
    assert len(form.calls) == 3


# ---------------------------------------------------------------- the bound


def test_the_default_bound_is_three() -> None:
    assert DEFAULT_MAX_ATTEMPTS == 3


def test_three_collisions_pause_with_a_masked_list(tmp_path: Path) -> None:
    addresses = ("one@example.test", "two@example.test", "three@example.test")
    vault = make_vault(tmp_path, *addresses)
    form = FakeForm(*([PageState.EMAIL_IN_USE] * 3))

    with pytest.raises(EmailInUseError) as caught:
        EmailStep(vault).run(form)

    error = caught.value
    assert error.code == E_EMAIL_IN_USE
    assert error.max_attempts == 3
    assert len(error.tried) == 3
    assert error.tried == tuple(mask_address(address) for address in addresses)
    message = str(error)
    for address in addresses:
        assert address not in message
        assert address.split("@")[0] not in message
    for address in addresses:
        assert vault.status(address) == "failed"
        assert vault.entries[address].reason == REGISTERED


def test_the_bound_is_configurable(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test")
    form = FakeForm(PageState.EMAIL_IN_USE, PageState.VERIFY_CODE)

    result = EmailStep(vault, max_attempts=2).run(form)

    assert result.address == "two@example.test"


def test_one_attempt_means_one_collision_pauses(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test")
    form = FakeForm(PageState.EMAIL_IN_USE, PageState.VERIFY_CODE)

    with pytest.raises(EmailInUseError):
        EmailStep(vault, max_attempts=1).run(form)

    assert form.calls == ["one@example.test"]


def test_a_bound_below_one_is_a_programming_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least one"):
        EmailStep(make_vault(tmp_path, "one@example.test"), max_attempts=0)


def test_the_bound_pauses_instead_of_burning_the_queue(tmp_path: Path) -> None:
    addresses = tuple(f"user{n}@example.test" for n in range(10))
    vault = make_vault(tmp_path, *addresses)
    form = FakeForm(*([PageState.EMAIL_IN_USE] * 3))

    with pytest.raises(EmailInUseError):
        EmailStep(vault).run(form)

    assert len(form.calls) == 3
    assert vault.summary().get("available", 0) == 7


# ---------------------------------------------------------------- the account record


def test_an_address_attached_to_a_confirmed_account_is_never_submitted(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "known@example.test", "fresh@example.test")
    form = FakeForm(PageState.VERIFY_CODE)

    result = EmailStep(vault, accounts=[account(email="known@example.test")]).run(form)

    assert result.address == "fresh@example.test"
    assert form.calls == ["fresh@example.test"]
    assert vault.status("known@example.test") == "used"
    assert vault.entries["known@example.test"].account == "acc-1"


def test_the_alias_used_field_counts_too(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "known@example.test", "fresh@example.test")
    form = FakeForm(PageState.VERIFY_CODE)

    result = EmailStep(vault, accounts=[account(alias="known@example.test")]).run(form)

    assert result.address == "fresh@example.test"


def test_a_non_confirmed_account_does_not_retire_an_address(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test")
    form = FakeForm(PageState.VERIFY_CODE)

    result = EmailStep(vault, accounts=[account(email="one@example.test", status="skipped")]).run(
        form
    )

    assert result.address == "one@example.test"
    assert vault.status("one@example.test") == "reserved"


def test_every_address_owned_by_an_account_is_an_empty_queue(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "known@example.test")

    with pytest.raises(EmailQueueEmpty) as caught:
        EmailStep(vault, accounts=[account(email="known@example.test")]).next_address()

    assert caught.value.code == E_VAULT_EXHAUSTED
    assert vault.status("known@example.test") == "used"


# ---------------------------------------------------------------- the empty queue


def test_an_empty_vault_is_a_typed_refusal(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)

    with pytest.raises(EmailQueueEmpty) as caught:
        EmailStep(vault).run(FakeForm(PageState.VERIFY_CODE))

    assert caught.value.code == E_VAULT_EXHAUSTED
    assert "add addresses" in str(caught.value)


# ---------------------------------------------------------------- no enumeration


def test_the_only_page_ever_opened_is_the_signup_form(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test", "three@example.test")
    form = FakeForm(PageState.EMAIL_IN_USE, PageState.EMAIL_IN_USE, PageState.VERIFY_CODE)

    EmailStep(vault).run(form)

    assert set(form.urls) == {SIGNUP_URL}
    assert not any("reset" in url or "forgot" in url for url in form.urls)


def test_the_module_has_no_probe_path() -> None:
    """No endpoint literal and no request builder exists in the source at all."""
    repo = Path(__file__).resolve().parents[1]
    text = (repo / "src" / "consent_signup" / "signup_email.py").read_text(encoding="utf-8")
    assert "http" not in text.lower()
    assert "urlopen" not in text
    assert "requests." not in text


# ---------------------------------------------------------------- what is printed


def test_an_attempt_masks_itself(tmp_path: Path) -> None:
    attempt = Attempt(
        address="secret.person@example.test",
        state=PageState.EMAIL_IN_USE,
        url=SIGNUP_URL,
    )

    assert "secret.person" not in repr(attempt)
    assert attempt.to_dict()["address"] == mask_address("secret.person@example.test")


def test_a_rotation_masks_itself(tmp_path: Path) -> None:
    rotation = Rotation(
        address="secret.person@example.test",
        state=PageState.VERIFY_CODE,
        attempts=(),
    )

    assert "secret.person" not in repr(rotation)
    assert rotation.to_dict()["address"] == mask_address("secret.person@example.test")


# ---------------------------------------------------------------- the classifier


def test_the_classifier_names_a_registered_address() -> None:
    verdict = classify(PageSignal(text="This email is already in use. Try another."))
    assert verdict.state is PageState.EMAIL_IN_USE
    assert verdict.needs_takeover is False


def test_a_registered_address_is_not_a_challenge() -> None:
    verdict = classify(PageSignal(text="That email is taken."))
    assert verdict.state is PageState.EMAIL_IN_USE


# ---------------------------------------------------------------- the taxonomy


def test_both_codes_exist_in_the_taxonomy() -> None:
    assert lookup(E_EMAIL_IN_USE).code == E_EMAIL_IN_USE
    assert lookup(E_VAULT_EXHAUSTED).code == E_VAULT_EXHAUSTED


def test_a_failed_reason_survives_a_reload(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test", "two@example.test")
    EmailStep(vault).run(FakeForm(PageState.EMAIL_IN_USE, PageState.VERIFY_CODE))

    reloaded = EmailVault(vault.source, vault.state_path)
    assert reloaded.entries["one@example.test"].status == "failed"
    assert reloaded.entries["one@example.test"].reason == REGISTERED


def test_a_used_entry_has_no_reason(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, "one@example.test")
    vault.mark_used("one@example.test")

    assert vault.entries["one@example.test"].to_dict().get("reason") is None
