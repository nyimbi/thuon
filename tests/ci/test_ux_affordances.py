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


def test_audit_lists_at_least_20_affordances_per_screen():
    doc = (ROOT / 'docs' / 'plans' / 'ux-affordances.md').read_text()
    sections = re.split(r'\n## ', doc)[1:]
    assert len(sections) >= 15
    for sec in sections:
        title = sec.split('\n', 1)[0]
        n = len(re.findall(r'^\d+\.', sec, re.M))
        assert n >= 20, f'{title}: only {n} affordances listed'
