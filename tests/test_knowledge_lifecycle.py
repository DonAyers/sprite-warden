import pytest
from spritewarden.learning.db import LearningDB
from spritewarden.learning.models import Source
from spritewarden.learning.acquisition import check_source, FetchResult


def test_raised_fetch_failure_is_persisted(tmp_path):
    db=LearningDB(tmp_path/'learn.db'); s=Source(id='s',provider='p',kind='md',url='https://example.test')
    db.upsert_source(s)
    def unavailable(*args,**kwargs): raise OSError('network unavailable')
    assert check_source(s,db,fetch_fn=unavailable)==[]
    assert db.source_health()[0]['successful']==0
    assert 'network unavailable' in db.source_health()[0]['error']


def test_database_connections_close_on_context_exit(tmp_path):
    import sqlite3
    db=LearningDB(tmp_path/'learn.db')
    with db._get_conn() as conn:
        conn.execute('SELECT 1')
    with pytest.raises(sqlite3.ProgrammingError): conn.execute('SELECT 1')


def test_watchers_and_doc_approval_propose_without_applying(tmp_path):
    from spritewarden.learning.project_watch import register_project
    from spritewarden.learning.registry import register_dependencies
    from spritewarden.learning.models import Proposal, DocEvent
    from spritewarden.learning.proposals import review
    db=LearningDB(tmp_path/'learn.db')
    for name in ['spritewarden.json','pipeline.json','AGENTS.md']:
        (tmp_path/name).write_text('{}')
    (tmp_path/'docs').mkdir(); (tmp_path/'docs'/'sprite-warden-issues.md').write_text('retraction')
    assert register_project(db,'project',tmp_path)==4
    assert register_dependencies(db,'provider',operation_docs=['https://example.test/edit'],skill_paths=[tmp_path/'AGENTS.md'])==2
    eid=db.insert_event(DocEvent(source_id='operation-doc',provider='provider',diff_text='- size\n+ no size'))
    pid=db.insert_proposal(Proposal(kind='review_doc_change',target='event',what='changed',how='review',why='drift',evidence={'event_id':eid}))
    review(db,pid,True)
    follow=[p for p in db.list_proposals() if p.kind=='change_param']
    assert len(follow)==1 and follow[0].status=='open'
    assert follow[0].evidence['automatic_application'] is False
    review(db,pid,True)
    assert len([p for p in db.list_proposals() if p.kind=='change_param'])==1


def test_failed_fetch_preserves_baseline_and_reports_capture(tmp_path):
    from spritewarden.learning.doctor import report
    db=LearningDB(tmp_path/'learn.db')
    s=Source(id='docs',provider='p',kind='md',url='https://example.test/docs')
    db.upsert_source(s)
    check_source(s,db,fetch_fn=lambda *a,**k: FetchResult(s.url,200,'good'))
    s=db.get_source(s.id)
    assert check_source(s,db,fetch_fn=lambda *a,**k: FetchResult(s.url,503,'bad')) == []
    assert db.latest_snapshot(s.id).body == 'good'
    health=report(db)
    assert health['sources']['failed'] == 1
    assert any('zero' in w for w in health['warnings'])
    check_source(db.get_source(s.id),db,fetch_fn=lambda *a,**k: FetchResult(s.url,304,not_modified=True))
    assert report(db)['sources']['failed'] == 0
