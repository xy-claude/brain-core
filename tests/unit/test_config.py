"""BrainConfig validation + yaml loading tests."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
from pydantic import ValidationError

from brain_core.config import BrainConfig


def write_yaml(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "brain.yaml"
    p.write_text(textwrap.dedent(body).lstrip(), encoding="utf-8")
    return p


def test_minimal_yaml(tmp_path: Path) -> None:
    path = write_yaml(tmp_path, "name: my-bot\n")
    cfg = BrainConfig.from_yaml(path)
    assert cfg.name == "my-bot"
    assert cfg.session.brief == "daily_brief.md" and cfg.cron.backup.keep == 14


def test_full_yaml_round_trip(tmp_path: Path) -> None:
    path = write_yaml(
        tmp_path,
        """
        name: journal-bot
        workspace:
          data_dir: ./custom-data
        session:
          brief: today.md
        cron:
          daily: "05:00"
        """,
    )
    cfg = BrainConfig.from_yaml(path)
    assert cfg.name == "journal-bot"
    assert cfg.workspace.data_dir == Path("./custom-data")
    assert cfg.session.brief == "today.md"
    assert cfg.cron.daily == "05:00"


def test_keys_removed_with_hindsight_still_load_and_are_named(tmp_path: Path) -> None:
    old = """
        name: old-bot
        stores:
          vault: ./vault
          hindsight:
            url: http://127.0.0.1:8888
            bank: old-bot-brain
            recall: false
        session:
          mental_models: [active-priorities]
          queue: ./data/hindsight_queue.jsonl
        cron:
          backup: {enabled: true, dir: ~/Backups/hindsight, keep: 7, database_url: pg0://hindsight}
        """
    cfg = BrainConfig.from_yaml(write_yaml(tmp_path, old))
    assert cfg._removed == [
        "stores.hindsight",
        "session.queue",
        "session.mental_models",
        "cron.backup.enabled",
        "cron.backup.dir",
        "cron.backup.database_url",
    ]
    assert cfg.cron.backup.keep == 7 and cfg.stores.vault == Path("vault")
    assert BrainConfig.from_yaml(write_yaml(tmp_path, "name: new-bot\n"))._removed == []
    # only those keys: an unknown one beside them still fails, at the top or inside a section
    for bad in (old + "garbage: stuff\n", old.replace("keep: 7", "keep: 7, folder: x")):
        with pytest.raises(ValidationError):
            BrainConfig.from_yaml(write_yaml(tmp_path, bad))


def test_missing_name_fails(tmp_path: Path) -> None:
    path = write_yaml(tmp_path, "version: 1.0.0\n")
    with pytest.raises(ValidationError):
        BrainConfig.from_yaml(path)


def test_empty_name_fails(tmp_path: Path) -> None:
    path = write_yaml(tmp_path, "name: '   '\n")
    with pytest.raises(ValidationError, match="name must not be empty"):
        BrainConfig.from_yaml(path)


def test_unknown_top_level_field_fails(tmp_path: Path) -> None:
    path = write_yaml(
        tmp_path,
        """
        name: x
        garbage: stuff
        """,
    )
    with pytest.raises(ValidationError):
        BrainConfig.from_yaml(path)


def test_not_a_mapping_fails(tmp_path: Path) -> None:
    path = tmp_path / "brain.yaml"
    path.write_text("- just a list\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must be a YAML mapping"):
        BrainConfig.from_yaml(path)


def test_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        BrainConfig.from_yaml(tmp_path / "nope.yaml")


def test_notes_folders_are_a_list_of_paths(tmp_path: Path) -> None:
    (tmp_path / "brain.yaml").write_text("name: A\nstores:\n  notes: [~/shared, ./memory]\n")
    cfg = BrainConfig.from_yaml(tmp_path / "brain.yaml")
    assert [p.as_posix() for p in cfg.stores.notes if isinstance(p, Path)] == ["~/shared", "memory"]


def test_a_notes_folder_can_carry_the_name_its_ids_use(tmp_path: Path) -> None:
    (tmp_path / "brain.yaml").write_text(
        "name: A\nstores:\n  notes: [~/shared, {path: ./memory, name: team}]\n"
    )
    cfg = BrainConfig.from_yaml(tmp_path / "brain.yaml")
    assert [getattr(p, "name", None) for p in cfg.stores.notes] == ["shared", "team"]


def test_derive_is_off_by_default() -> None:
    assert BrainConfig.model_validate({"name": "a"}).derive is None


def test_derive_block_takes_its_defaults() -> None:
    d = BrainConfig.model_validate({"name": "a", "derive": {}}).derive
    assert d is not None
    assert (d.runner, d.model, d.calls, d.backfill_days) == ("api", "claude-haiku-5-5", 6, 2)


def test_derive_block_refuses_unknown_keys() -> None:
    with pytest.raises(ValidationError):
        BrainConfig.model_validate({"name": "a", "derive": {"enabled": True}})


def test_derive_calls_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        BrainConfig.model_validate({"name": "a", "derive": {"calls": 0}})


def test_derive_backfill_cannot_be_negative() -> None:
    with pytest.raises(ValidationError):
        BrainConfig.model_validate({"name": "a", "derive": {"backfill_days": -1}})


def test_dream_is_off_by_default() -> None:
    assert BrainConfig.model_validate({"name": "a"}).dream is None


def test_dream_block_takes_its_defaults() -> None:
    d = BrainConfig.model_validate({"name": "a", "dream": {}}).dream
    assert d is not None
    assert (d.runner, d.model, d.calls, d.min_new) == ("api", "claude-haiku-5-5", 4, 20)


def test_dream_block_refuses_unknown_keys() -> None:
    with pytest.raises(ValidationError):
        BrainConfig.model_validate({"name": "a", "dream": {"weekly": True}})


@pytest.mark.parametrize("bad", [{"calls": 0}, {"calls": -1}, {"min_new": -1}])
def test_dream_block_refuses_counts_below_their_floor(bad: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        BrainConfig.model_validate({"name": "a", "dream": bad})


def test_derive_backfill_is_at_most_fourteen_days() -> None:
    with pytest.raises(ValidationError):
        BrainConfig.model_validate({"name": "a", "derive": {"backfill_days": 15}})
    d = BrainConfig.model_validate({"name": "a", "derive": {"backfill_days": 14}}).derive
    assert d is not None and d.backfill_days == 14
