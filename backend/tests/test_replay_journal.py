import pytest

from scripts.replay_journal import ReplayJournal


def test_resume_uses_committed_cases_and_rejects_configuration_changes(tmp_path):
    path = tmp_path / 'replay.sqlite3'
    first = ReplayJournal(path, {'dataset': 'first'}, resume=False)
    first.record({'case': 'one', 'matched': True})
    first.close()
    with pytest.raises(ValueError, match='configuration differs'):
        ReplayJournal(path, {'dataset': 'second'}, resume=True)
    resumed = ReplayJournal(path, {'dataset': 'first'}, resume=True)
    assert resumed.rows() == [{'case': 'one', 'matched': True}]
    resumed.record({'case': 'two', 'matched': False})
    assert len(resumed.rows()) == 2
    resumed.close()
