"""Session mail plan: multiple inboxes, round-robin aliases, trick choice per session (#50)."""

from __future__ import annotations

from pathlib import Path

import pytest

from consent_signup.aliases import AliasTrick
from consent_signup.cli import select_inboxes
from consent_signup.mailplan import (
    DEFAULT_MAILBOXES,
    DEFAULT_PLAN,
    AddressChoice,
    Inbox,
    MailPlan,
    MailPlanError,
    mailbox_secret_for,
    parse_inboxes,
)


def sample_inboxes() -> list[Inbox]:
    return [
        Inbox("alpha@gmail.com", "alpha"),
        Inbox("beta@gmail.com", "beta"),
        Inbox("gamma@gmail.com", "gamma"),
    ]


def test_parse_inboxes_accepts_label_and_bare() -> None:
    text = "work=john.doe@gmail.com\njane@gmail.com"
    inboxes = parse_inboxes(text)
    assert len(inboxes) == 2
    assert inboxes[0].label == "work"
    assert inboxes[1].label == ""


def test_parse_inboxes_accepts_same_bare_local_part() -> None:
    """Same bare part, different dots = different inboxes (different identities)."""
    text = "john@gmail.com\njohn.doe@gmail.com"
    inboxes = parse_inboxes(text)
    assert len(inboxes) == 2
    # They have different identities: john@gmail.com vs johndoe@gmail.com
    assert inboxes[0].identity == "john@gmail.com"
    assert inboxes[1].identity == "johndoe@gmail.com"


def test_plan_renders_and_saves(tmp_path: Path) -> None:
    plan = MailPlan(inboxes=tuple(sample_inboxes()), trick=AliasTrick.DOT)
    text = plan.render()
    assert "3 inbox(es)" in text
    assert "trick dot" in text

    path = plan.save(tmp_path / "plan.json")
    assert path.exists()
    loaded = MailPlan.load(path)
    assert loaded.trick is AliasTrick.DOT
    assert [i.address for i in loaded.inboxes] == [
        "alpha@gmail.com",
        "beta@gmail.com",
        "gamma@gmail.com",
    ]


def test_plan_rejects_empty_and_duplicates() -> None:
    with pytest.raises(MailPlanError):
        MailPlan(inboxes=())
    with pytest.raises(MailPlanError):
        MailPlan(inboxes=(sample_inboxes()[0], sample_inboxes()[0]))


def test_select_inboxes_works() -> None:
    inboxes = sample_inboxes()
    chosen = select_inboxes(inboxes, "all")
    assert len(chosen) == 3

    chosen = select_inboxes(inboxes, "1,3")
    assert [i.address for i in chosen] == ["alpha@gmail.com", "gamma@gmail.com"]

    chosen = select_inboxes(inboxes, "alpha,gamma@gmail.com")
    assert len(chosen) == 2


def test_select_inboxes_rejects_bad_indices() -> None:
    with pytest.raises(MailPlanError):
        select_inboxes(sample_inboxes(), "5")


def test_mail_generator_round_robin_and_respects_trick(tmp_path: Path) -> None:
    plan = MailPlan(inboxes=tuple(sample_inboxes()), trick=AliasTrick.DOT)
    gen = plan.generator(seed=1)

    first = gen.next_address()
    second = gen.next_address()
    third = gen.next_address()
    fourth = gen.next_address()

    assert first is not None and second is not None
    assert first.inbox != second.inbox
    # Round robin with 3 inboxes: alpha, beta, gamma, then back to alpha
    assert third.inbox.address == "gamma@gmail.com"
    assert fourth.inbox == first.inbox

    # Trick=DOT means no plus tags should appear
    for alias in [first.alias, second.alias, third.alias, fourth.alias]:
        assert "+" not in alias


def test_mail_generator_uses_plus_when_dots_exhausted(tmp_path: Path) -> None:
    inboxes = [Inbox("ab@gmail.com", "short")]  # only 1 dot variant possible
    plan = MailPlan(inboxes=tuple(inboxes), trick=AliasTrick.PLUS)
    gen = plan.generator(seed=1, max_aliases=10)

    aliases = [gen.next_address().alias for _ in range(5)]
    assert any("+" in a for a in aliases)


def test_mail_generator_both_uses_dots_then_plus(tmp_path: Path) -> None:
    inboxes = [Inbox("ab@gmail.com", "short")]
    plan = MailPlan(inboxes=tuple(inboxes), trick=AliasTrick.BOTH)
    gen = plan.generator(seed=1, max_aliases=10)

    aliases = [gen.next_address().alias for _ in range(5)]
    # At least one dot variant and at least one plus tag
    assert any("." in a and "+" not in a for a in aliases)
    assert any("+" in a for a in aliases)


def test_mail_generator_exhausted_returns_none(tmp_path: Path) -> None:
    inboxes = [Inbox("ab@gmail.com", "short")]
    plan = MailPlan(inboxes=tuple(inboxes), trick=AliasTrick.DOT)
    gen = plan.generator(seed=1, max_aliases=1)  # tiny budget

    gen.next_address()
    assert gen.next_address() is None


def test_alias_trick_defaults_to_dot() -> None:
    plan = MailPlan(inboxes=tuple(sample_inboxes()))
    assert plan.trick is AliasTrick.DOT


def test_alias_trick_is_case_insensitive() -> None:
    plan = MailPlan(inboxes=tuple(sample_inboxes()), trick="PLUS")
    assert plan.trick is AliasTrick.PLUS


def test_mailbox_secret_for_derives_from_identity() -> None:
    ref = mailbox_secret_for("john.doe+shop@gmail.com")
    assert ref == "consent-signup/mailbox:johndoe@gmail.com"

    ref = mailbox_secret_for("jane@gmail.com")
    assert ref == "consent-signup/mailbox:jane@gmail.com"


def test_alias_choice_carries_inbox() -> None:
    inbox = Inbox("john@gmail.com", "work")
    choice = AddressChoice(alias="j.ohn@gmail.com", inbox=inbox)
    assert choice.identity == inbox.identity


def test_inbox_dot_capacity_matches_alias_count() -> None:
    inbox = Inbox("abcde@gmail.com", "test")
    # 5 letters -> 2**4 - 1 = 15 variants
    assert inbox.dot_capacity == 15


def test_inbox_long_local_part_has_zero_dot_capacity() -> None:
    inbox = Inbox("abcdefghijklmnop@gmail.com", "long")
    assert inbox.dot_capacity == 0


def test_mail_plan_load_and_save_round_trip(tmp_path: Path) -> None:
    plan = MailPlan(inboxes=tuple(sample_inboxes()), trick=AliasTrick.PLUS)
    path = plan.save(tmp_path / "plan.json")

    loaded = MailPlan.load(path)
    assert loaded.trick is AliasTrick.PLUS
    assert [i.address for i in loaded.inboxes] == [i.address for i in plan.inboxes]


def test_default_paths_are_defined() -> None:
    assert Path("data/mailboxes.txt") == DEFAULT_MAILBOXES
    assert Path("data/mailplan.json") == DEFAULT_PLAN


def test_plan_json_has_schema() -> None:
    plan = MailPlan(inboxes=tuple(sample_inboxes()), trick=AliasTrick.BOTH)
    data = plan.to_dict()
    assert data["schema"] == 1
    assert data["trick"] == "both"
    assert len(data["inboxes"]) == 3


def test_inbox_rejects_non_gmail_address() -> None:
    from consent_signup.aliases import AddressError, GmailAddress

    with pytest.raises(AddressError):
        GmailAddress.parse("not@yahoo.com")

    with pytest.raises(AddressError):
        Inbox("not@yahoo.com")


def test_select_inboxes_case_insensitive() -> None:
    inboxes = [Inbox("ALPHA@GMAIL.COM", "Alpha")]
    chosen = select_inboxes(inboxes, "alpha")
    assert chosen[0].address == "alpha@gmail.com"


def test_select_inboxes_preserves_order_and_deduplicates() -> None:
    inboxes = sample_inboxes()
    chosen = select_inboxes(inboxes, "1,2,1,3")
    assert [i.address for i in chosen] == ["alpha@gmail.com", "beta@gmail.com", "gamma@gmail.com"]
