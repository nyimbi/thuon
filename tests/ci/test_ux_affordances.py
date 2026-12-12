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


def test_audit_lists_at_least_20_affordances_per_screen():
    doc = (ROOT / 'docs' / 'plans' / 'ux-affordances.md').read_text()
    sections = re.split(r'\n## ', doc)[1:]
    assert len(sections) >= 15
    for sec in sections:
        title = sec.split('\n', 1)[0]
        n = len(re.findall(r'^\d+\.', sec, re.M))
        assert n >= 20, f'{title}: only {n} affordances listed'
