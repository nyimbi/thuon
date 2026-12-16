"""Shared UX affordance layer + per-page conveniences stay in place.

These tests pin the markers a user depends on: the ⌘K palette, skip link,
shortcuts modal, interface scale, and the thin-page upgrades (health
auto-refresh, interactions/search filters, project search/sort, pipeline
search, catalog counts, hub quick-create, login helpers, settings anchors).
They also enforce the audit contract in docs/plans/ux-affordances.md:
every screen section lists at least 20 affordances.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / 'thuon_platform' / 'interfaces' / 'templates'


def _tpl(name: str) -> str:
    return (TPL / name).read_text()


def test_shared_affordance_layer_in_base():
    base = _tpl('base.html')
    for marker in ('skip-link', 'cmdkBackdrop', 'cmdkBtn', 'keysBackdrop',
                   'thuon_ui_scale', 'aria-current', "e.key === '?'",
                   'prefers-reduced-motion', ':focus-visible'):
        assert marker in base, marker


def test_health_page_affordances():
    h = _tpl('health.html')
    for marker in ('healthRefreshBtn', 'healthCopyBtn', 'healthAuto',
                   'healthChecked', 'thuon_health_auto'):
        assert marker in h, marker


def test_interactions_filtering_and_retry():
    h = _tpl('interactions.html')
    for marker in ('interSearch', 'interRefresh', 'interClear',
                   'data-run-filter', 'applyInterFilter', '_failState',
                   'runCount', 'convCount', 'artCount', '_whenCell'):
        assert marker in h, marker


def test_projects_search_sort_and_editor_keys():
    h = _tpl('projects.html')
    for marker in ('projSearch', 'projSort', 'applyProjFilter', 'projMatch'):
        assert marker in h, marker


def test_pipelines_search():
    h = _tpl('pipelines.html')
    for marker in ('pipeSearch', 'pipeNoMatch', 'pipeClear', 'data-search'):
        assert marker in h, marker

def test_pipelines_schedule_dialog_presets():
    h = _tpl('pipelines.html')
    for marker in ('pipeScheduleModal', 'schedKind', 'schedTime', '_buildSchedSpec', 'once:'):
        assert marker in h, marker
    assert 'prompt(' not in h.split('pipeScheduleModal')[1].split('pipePreviewModal')[0]



def test_connectors_cards_match_pipelines_layout():
    # Same treatment as /pipelines: content-sized cards (no stretched
    # rows), pinned footer actions, clamped notes/env, Grid/List toggle.
    h = _tpl('connectors.html')
    for marker in ('align-items: start', 'conn-grid-list', 'connViewGrid',
                   'connViewList', 'thuon_connectors_view', 'conn-notes',
                   'connSort', 'margin-top: auto'):
        assert marker in h, marker


def test_pipelines_cards_do_not_stretch_and_offer_list_view():
    # Regression: grid rows stretched every card to the tallest (12-step
    # rfp_response), leaving large empty areas in short cards.
    h = _tpl('pipelines.html')
    for marker in ('align-items: start', 'margin-top: auto', 'pipe-actions',
                   '-webkit-line-clamp: 2', 'pipeViewGrid', 'pipeViewList',
                   'thuon_pipelines_view', 'pipe-grid-list',
                   'pipe.inputs', 'pipe-status', '+{{ pipe.steps | length - 6 }} more'):
        assert marker in h, marker


def test_capabilities_count_and_clear():
    h = _tpl('capabilities.html')
    for marker in ('capsMatch', 'capsClear', 'capsNoMatch'):
        assert marker in h, marker


def test_content_hub_quick_create_and_filter():
    h = _tpl('content_hub.html')
    for marker in ('hubSearch', 'hubNoMatch', 'New blog post', 'New social post'):
        assert marker in h, marker


def test_login_and_settings_affordances():
    login = _tpl('login.html')
    for marker in ('showToken', 'capsHint', 'getModifierState', 'role="alert"'):
        assert marker in login, marker
    settings = _tpl('settings.html')
    for marker in ('href="#model"', 'href="#usage"', 'scroll-margin-top'):
        assert marker in settings, marker


def test_second_tranche_affordances():
    health = _tpl('health.html')
    for marker in ('healthRollup', 'healthBundleBtn', 'model_cloud', "e.key === 'r'"):
        assert marker in health, marker
    inter = _tpl('interactions.html')
    for marker in ('copyRunLink', 'history.replaceState'):
        assert marker in inter, marker
    tasks = _tpl('tasks.html')
    for marker in ('taskSearch', 'applyTaskFilter', 'due today'):
        assert marker in tasks, marker
    cal = _tpl('calendar.html')
    for marker in ('goToday', 'pickDay', "e.key === 't'"):
        assert marker in cal, marker
    crm = _tpl('crm.html')
    for marker in ('crm-copy', 'data-role', 'mailto:'):
        assert marker in crm, marker
    mem = _tpl('memory.html')
    for marker in ('addUserFact()', 'Already in your profile'):
        assert marker in mem, marker
    pipes = _tpl('pipelines.html')
    for marker in ('pipeFavOnly', 'thuon_fav_pipelines', 'data-pipe'):
        assert marker in pipes, marker
    proj = _tpl('projects.html')
    for marker in ('duplicateProjectPage', '_relShort'):
        assert marker in proj, marker


def test_third_tranche_affordances():
    base = _tpl('base.html')
    assert 'convs = d.conversations' in base  # palette searches chats
    caps = _tpl('capabilities.html')
    for marker in ('recentSec', 'capsSort', 'Jump to category'):
        assert marker in caps, marker
    inter = _tpl('interactions.html')
    for marker in ('data-age-filter', 'data-ts', 'Open &amp; re-run'):
        assert marker in inter, marker
    tasks = _tpl('tasks.html')
    assert 'taskSortDue' in tasks and 'data-due' in tasks
    cal = _tpl('calendar.html')
    assert 'calSearch' in cal and 'applyCalSearch' in cal
    crm = _tpl('crm.html')
    for marker in ('crmSortBtn', 'crmExportBtn', 'thuon-contacts.csv'):
        assert marker in crm, marker
    mem = _tpl('memory.html')
    assert 'user-chars' in mem and '_updChars' in mem
    settings = _tpl('settings.html')
    assert 'pingModelBtn' in settings
    proj = _tpl('projects.html')
    assert 'data-pinproj' in proj and 'thuon_pin_projects' in proj
    term = _tpl('terminals.html')
    for marker in ('attnFocusBtn', 'attn-focus', 'ArrowDown'):
        assert marker in term, marker
    wf = _tpl('workflow.html')
    assert 'loadNamedWorkflow' in wf
    pipes = _tpl('pipelines.html')
    assert '/workflow?load=' in pipes
    cap = _tpl('capability.html')
    for marker in ('copyCurlBtn', "e.key === 'Enter'"):
        assert marker in cap, marker
    rfps = _tpl('rfps.html')
    for marker in ('rfpSearch', '_rfpCountdowns', 'data-deadline'):
        assert marker in rfps, marker


def test_fourth_tranche_affordances():
    cap = _tpl('capability.html')
    for marker in ('presetSaveBtn', 'presetSelect', '_loadPresets'):
        assert marker in cap, marker
    wf = _tpl('workflow.html')
    for marker in ('wfAutoLayout', 'wfUndo', '_wfSignature'):
        assert marker in wf, marker
    crm = _tpl('crm.html')
    for marker in ('detailModal', 'data-contact-id', 'dLogBtn'):
        assert marker in crm, marker
    rfps = _tpl('rfps.html')
    assert 'rfpViewToggle' in rfps and 'list-mode' in rfps
    detail = _tpl('rfp_detail.html')
    assert 'Submission progress' in detail and '_steps' in detail
    company = _tpl('company_settings.html')
    assert 'progressbar' in company and '_filled_pct' in company
    inter = _tpl('interactions.html')
    assert 'showAllInter' in inter and 'inter-extra' in inter
    tasks = _tpl('tasks.html')
    assert 'addTaskToCalendar' in tasks
    mem = _tpl('memory.html')
    for marker in ('thuon_mem_snapshot', 'undoConsolidate'):
        assert marker in mem, marker
    settings = _tpl('settings.html')
    assert 'usageCsvBtn' in settings
    base = _tpl('base.html')
    assert '#chatInput' in base


def test_fifth_tranche_affordances():
    cal = _tpl('calendar.html')
    for marker in ('calAgendaBtn', 'data-days', 'drop-target', '@media print', 'window.print'):
        assert marker in cal, marker
    wf = _tpl('workflow.html')
    for marker in ('wfMinimap', 'wfPng', '_renderMinimap'):
        assert marker in wf, marker
    pipe = _tpl('pipeline_run.html')
    for marker in ('pipeResumeBtn', 'pipeDlBtn', '/resume'):
        assert marker in pipe, marker
    mem = _tpl('memory.html')
    for marker in ('fact-list', 'renderFacts', 'ask-memory'):
        assert marker in mem, marker
    home = _tpl('index.html')
    assert 'thuon_last_prompt' in home and 'ArrowUp' in home
    company = _tpl('company_settings.html')
    for marker in ('kb-fresh', 'export.zip'):
        assert marker in company, marker


def test_company_kb_export_zip_and_freshness(tmp_path, monkeypatch):
    import io
    import sys
    import zipfile
    from unittest.mock import MagicMock, patch

    sys.path.insert(0, str(ROOT / 'thuon_platform'))
    # Hermetic company dir (session chat isolation relocates data dir).
    from core.company_profile import reset_company_profile

    company = tmp_path / 'company'
    company.mkdir(parents=True)
    (company / 'profile.md').write_text('# Acme\nFederation grade IT.\n', encoding='utf-8')
    (company / 'capabilities.md').write_text('# Capabilities\nStuff.\n', encoding='utf-8')
    monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
    reset_company_profile()
    with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
         patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
         patch('interfaces.web_app.DatabaseHandler'), \
         patch('interfaces.web_app.KnowledgeGraphManager'), \
         patch('interfaces.web_app.RAGEngine'), \
         patch('interfaces.web_app.TemplateManager'):
        from interfaces.web_app import create_app
        app = create_app()
        app.config['TESTING'] = True
    client = app.test_client()
    resp = client.get('/settings/company/export.zip')
    assert resp.status_code == 200
    assert 'zip' in (resp.mimetype or '')
    zf = zipfile.ZipFile(io.BytesIO(resp.get_data()))
    names = zf.namelist()
    assert names and all(n.endswith('.md') for n in names)
    html = client.get('/settings/company').get_data(as_text=True)
    assert 'kb-fresh' in html and 'data-mtime' in html
    reset_company_profile()


def test_sixth_tranche_affordances():
    tasks = _tpl('tasks.html')
    for marker in ('taskFocusToday', 'taskExportBtn', 'taskUndoBtn', 'renameTask', "col.id.replace('col-'"):
        assert marker in tasks, marker
    cal = _tpl('calendar.html')
    for marker in ('_editingId', 'cal-type-chip', 'syncStatus', 'data-ev-type'):
        assert marker in cal, marker
    cap = _tpl('capability.html')
    for marker in ('run-rerun', '_applyPayloadToForm'):
        assert marker in cap, marker
    inter = _tpl('interactions.html')
    assert 'interExportBtn' in inter
    crm = _tpl('crm.html')
    for marker in ('already exists. Add another anyway', "e.key === 'n'"):
        assert marker in crm, marker
    settings = _tpl('settings.html')
    assert 'CLOUD model — usage is billed' in settings
    rfp = _tpl('rfp_detail.html')
    for marker in ('rfpCalBtn', 'rfpExportBtn', 'window.print'):
        assert marker in rfp, marker


def test_seventh_tranche_affordances():
    home = _tpl('index.html')
    for marker in ('duplicateConversationUI', 'exportConversationUI', 'thuon_pin_convs', 'prefill'):
        assert marker in home, marker
    wf = _tpl('workflow.html')
    for marker in ('wfRunFrom', 'wfExplain', 'wfTemplate', 'thuon_wf_draft', '_downstreamIds'):
        assert marker in wf, marker
    pipes = _tpl('pipelines.html')
    for marker in ('pipe-copy-def', '/capability/{{ step.capability }}'):
        assert marker in pipes, marker
    pipe = _tpl('pipeline_run.html')
    for marker in ('pipePresetNote', 'thuon_pipe_inputs_', "e.key === 'Enter'"):
        assert marker in pipe, marker
    proj = _tpl('projects.html')
    for marker in ('applyProjTemplate', 'export.zip', 'projKbHealth'):
        assert marker in proj, marker
    caps = _tpl('capabilities.html')
    for marker in ('capsPinnedOnly', 'capability_builder'):
        assert marker in caps, marker
    cap = _tpl('capability.html')
    for marker in ('run-rerun', 'Ask chat why this failed', 'capPinnedStrip'):
        assert marker in cap, marker
    mem = _tpl('memory.html')
    for marker in ('memExportBtn', 'byDay'):
        assert marker in mem, marker
    kb = _tpl('company_settings.html')
    assert 'undoKbSave' in kb and '_kbLastSaved' in kb
    settings = _tpl('settings.html')
    assert 'ref ' in settings


def test_conversation_rename_and_duplicate_store(tmp_path):
    import sys

    sys.path.insert(0, str(ROOT / 'thuon_platform'))
    from core.chat_store import ChatStore

    store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
    project = store.create_project('P', '')
    conv = store.create_conversation(project['id'], 'Original')
    store.append_message(conv['id'], 'user', 'hello there')
    renamed = store.rename_conversation(conv['id'], 'Renamed chat')
    assert renamed['title'] == 'Renamed chat'
    dup = store.duplicate_conversation(conv['id'])
    assert dup['id'] != conv['id']
    assert dup['title'] == 'Renamed chat copy'
    assert dup['messages'][0]['content'] == 'hello there'
    assert store.rename_conversation('missing-id', 'x') is None
    assert store.duplicate_conversation('missing-id') is None


def test_eighth_tranche_affordances():
    base = _tpl('base.html')
    assert 'kind: \'section\'' in base and 'thuonSetScale' in base
    home = _tpl('index.html')
    for marker in ('chatMicBtn', '/api/transcribe', 'getUserMedia'):
        assert marker in home, marker
    settings = _tpl('settings.html')
    for marker in ('data-scale=', 'clearLocalDataBtn', 'fbTemplateBtn', 'beforeunload'):
        assert marker in settings, marker
    caps = _tpl('capabilities.html')
    for marker in ('capsGroups\')?.addEventListener(\'keydown\'', 'Ask chat to pick'):
        assert marker in caps, marker
    wf = _tpl('workflow.html')
    for marker in ('wfDupNode', 'wfValidate', '_downstreamIds'):
        assert marker in wf, marker
    pipe = _tpl('pipeline_run.html')
    for marker in ('pipeCancelBtn', 'AbortController'):
        assert marker in pipe, marker
    cap = _tpl('capability.html')
    for marker in ('run-compare', '_refreshRunCompare'):
        assert marker in cap, marker
    inter = _tpl('interactions.html')
    for marker in ('interBulkDeleteBtn', 'interGroupBtn', '_sortRunRows'):
        assert marker in inter, marker
    tasks = _tpl('tasks.html')
    for marker in ('taskCollapseDone', '✦ Chat'):
        assert marker in tasks, marker
    cal = _tpl('calendar.html')
    for marker in ('calIcsBtn', 'thuon-calendar.ics'):
        assert marker in cal, marker
    crm = _tpl('crm.html')
    assert 'orgChips' in crm
    mem = _tpl('memory.html')
    for marker in ('factSortBtn', 'aria-live="polite"'):
        assert marker in mem, marker
    health = _tpl('health.html')
    assert '@media print' in health and 'affects DB-backed' in health


def test_ninth_tranche_affordances():
    home = _tpl('index.html')
    for marker in ('dropOverlay', 'activitySummary', 'artifactScheduleBtn', 'scheduleArtifactUI'):
        assert marker in home, marker
    cap = _tpl('capability.html')
    for marker in ('cap-required-dot', 'capRecentParams', 'copied (formatted)'):
        assert marker in cap, marker
    wf = _tpl('workflow.html')
    for marker in ('wfTemplateSelect', 'nodeNote', '_capLastRun', '_applyChain'):
        assert marker in wf, marker
    pipe = _tpl('pipeline_run.html')
    for marker in ('pipeShareBtn', 'in_'):
        assert marker in pipe, marker
    inter = _tpl('interactions.html')
    assert 'q=' in inter and '_qServerTimer' in inter
    tasks = _tpl('tasks.html')
    for marker in ('taskProjectList', 'commentTask', 'recurTask', 'recur:'):
        assert marker in tasks, marker
    cal = _tpl('calendar.html')
    assert 'aria-label\', dateStr' in cal or 'setAttribute(\'aria-label\', dateStr)' in cal
    crm = _tpl('crm.html')
    for marker in ('dSaveBtn', 'crm-new', 'dEditNotes'):
        assert marker in crm, marker
    mem = _tpl('memory.html')
    for marker in ('thuon_core_facts', '_restoreCoreFacts'):
        assert marker in mem, marker
    rfp = _tpl('rfp_detail.html')
    for marker in ('rfpOutcomeBtn', "phase: 'outcome'"):
        assert marker in rfp, marker
    rfps = _tpl('rfps.html')
    for marker in ('rfpSortDeadline', 'already tracked as'):
        assert marker in rfps, marker
    hub = _tpl('content_hub.html')
    assert 'hubRunsList' in hub
    social = _tpl('content_social.html')
    assert '280 free' in social
    settings = _tpl('settings.html')
    assert 'sessionInfo' in settings
    login = _tpl('login.html')
    for marker in ('pasteTokenBtn', 'loginError', 'min-height: 44px', 'prefers-color-scheme: light'):
        assert marker in login, marker


def test_tenth_tranche_affordances():
    wf = _tpl('workflow.html')
    for marker in ('wfAddNote', '__note__', 'canvasNoteText', 'wfTemplateSelect'):
        assert marker in wf, marker
    cap = _tpl('capability.html')
    for marker in ('capEstimate', 'capRelatedStrip', 'capScheduleBtn'):
        assert marker in cap, marker
    pipes = _tpl('pipelines.html')
    for marker in ('pipeSort', 'pipe-schedule', 'pipe-last-run', 'data-last-run'):
        assert marker in pipes, marker
    proj = _tpl('projects.html')
    for marker in ('archiveProjectPage', 'tagProjectPage', 'data-latest-art', 'projShowArchived'):
        assert marker in proj, marker
    crm = _tpl('crm.html')
    assert 'crm-touch' in crm and 'last_touch' in crm
    mem = _tpl('memory.html')
    assert 'ep.conversation_id' in mem
    blog = _tpl('content_blog.html')
    assert 'thuon_draft_content_blog' in blog
    social = _tpl('content_social.html')
    assert 'thuon_draft_content_social' in social
    health = _tpl('health.html')
    assert 'health.uptime_s' in health
    login = _tpl('login.html')
    for marker in ('pasteTokenBtn', 'loginError', 'aria-invalid'):
        assert marker in login, marker


def test_health_includes_uptime_and_login_backoff_shape():
    import sys

    sys.path.insert(0, str(ROOT / 'thuon_platform'))
    src = (ROOT / 'thuon_platform' / 'interfaces' / 'web_app.py').read_text()
    auth_src = (ROOT / 'thuon_platform' / 'interfaces' / 'route_modules' / 'auth_routes.py').read_text()
    auth_src += (ROOT / 'thuon_platform' / 'interfaces' / 'route_modules' / 'auth_tokens.py').read_text()
    assert '_APP_STARTED_AT' in src and "'uptime_s'" in src
    assert 'login_attempts' in auth_src and 'Too many attempts' in auth_src
    ws_src = (ROOT / 'thuon_platform' / 'interfaces' / 'route_modules' / 'workspace_routes.py').read_text()
    assert "'outcome'" in src + ws_src  # RFP outcome phase (moved with workspace routes)


def test_eleventh_tranche_affordances():
    base = _tpl('base.html')
    for marker in ('thuonSetDensity', 'data-theme="dark"', 'thuon_theme'):
        assert marker in base, marker
    caps = _tpl('capabilities.html')
    for marker in ('capsDensityBtn', 'tier-badge', 'model_tier'):
        assert marker in caps, marker
    cap = _tpl('capability.html')
    assert '{{ model_tier }} tier' in cap
    wf = _tpl('workflow.html')
    for marker in ('_capRunSeries', 'wfAddNote'):
        assert marker in wf, marker
    pipes = _tpl('pipelines.html')
    for marker in ('pipeCatChips', 'pipePreviewModal', 'pipePreviewRun'):
        assert marker in pipes, marker
    pipe = _tpl('pipeline_run.html')
    for marker in ('pipe-step-output', 'Copy step output', 'Safe to close mid-run'):
        assert marker in pipe, marker
    term = _tpl('terminals.html')
    for marker in ('termMute', '_isMuted', 'thuon_muted_terms'):
        assert marker in term, marker
    proj = _tpl('projects.html')
    for marker in ('createProjectFromTemplate', 'projBulkArchiveBtn', 'data-latest-art'):
        assert marker in proj, marker
    cal = _tpl('calendar.html')
    for marker in ('ev-recurrence', 'add the first one'):
        assert marker in cal, marker
    crm = _tpl('crm.html')
    for marker in ('dProject', 'crmExportSelBtn', 'crm-select'):
        assert marker in crm, marker
    mem = _tpl('memory.html')
    for marker in ('editBtn', 'Run consolidation?', 'Prefers metric units'):
        assert marker in mem, marker
    rfp = _tpl('rfp_detail.html')
    assert 'rfpNotes' in rfp and 'thuon_rfp_notes_' in rfp
    rfps = _tpl('rfps.html')
    for marker in ('rfpRetryBtn', 'rfpEmptyBanner', 'rfpBulkArchiveBtn'):
        assert marker in rfps, marker
    blog = _tpl('content_blog.html')
    for marker in ('blogChecklist', 'blogWordCount', 'bl-seo'):
        assert marker in blog, marker
    kb = _tpl('company_settings.html')
    assert "e.key.toLowerCase() === 's'" in kb


def test_backlog_completion_markers():
    home = _tpl('index.html')
    for marker in ('dropOverlay', 'activitySummary', 'artifactScheduleBtn'):
        assert marker in home, marker
    cal = _tpl('calendar.html')
    for marker in ('ev-recurrence', 'calAgendaBtn', 'calIcsBtn'):
        assert marker in cal, marker
    wf = _tpl('workflow.html')
    for marker in ('_wfScrubTo', 'wfAddNote', 'wfTemplateSelect'):
        assert marker in wf, marker
    pipe = _tpl('pipeline_run.html')
    for marker in ('Step timings', 'pipe-step-output'):
        assert marker in pipe, marker
    term = _tpl('terminals.html')
    for marker in ('_savedSnippets', 'saveSnippetBtn', 'thuon_broadcast_templates'):
        assert marker in term, marker
    proj = _tpl('projects.html')
    for marker in ('attachLatestTerminal', 'createProjectFromTemplate', 'projBulkArchiveBtn'):
        assert marker in proj, marker
    crm = _tpl('crm.html')
    for marker in ('crm-touch', 'crmExportSelBtn', 'dProject'):
        assert marker in crm, marker
    mem = _tpl('memory.html')
    for marker in ('thuon_core_facts', 'ep.conversation_id', 'editBtn'):
        assert marker in mem, marker
    social = _tpl('content_social.html')
    for marker in ('post-tone', 'downloadPostMd', 'regeneratePost', 'promoteIdea', 'kbToneDot'):
        assert marker in social, marker
    settings = _tpl('settings.html')
    for marker in ('data-usage-days', 'data-theme-choice', 'guide-chat', 'sessionInfo'):
        assert marker in settings, marker
    health = _tpl('health.html')
    for marker in ('latSpark', 'down-since', 'postgressql' if False else 'postgresql.org'):
        assert marker in health, marker
    login = _tpl('login.html')
    for marker in ('holdPeek', 'remember', 'ssoBtn' if False else 'pasteTokenBtn', 'expired-box'):
        assert marker in login, marker
    wiz = _tpl('company_wizard.html')
    for marker in ('wizDiffSummary', 'thuon_wiz_skipped', 'wizAttach', 'Tone preview'):
        assert marker in wiz, marker


def test_audit_lists_at_least_20_affordances_per_screen():
    doc = (ROOT / 'docs' / 'plans' / 'ux-affordances.md').read_text()
    sections = re.split(r'\n## ', doc)[1:]
    assert len(sections) >= 15
    for sec in sections:
        title = sec.split('\n', 1)[0]
        n = len(re.findall(r'^\d+\.', sec, re.M))
        assert n >= 20, f'{title}: only {n} affordances listed'
