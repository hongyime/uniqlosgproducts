"""Merge only reviewed bot heads with explicitly required, passing checks.

Run from the default branch; never check out a pull request with this token.
Repositories without a required Build check remain open for manual review.
Vercel projects must also make their deployment check required before enabling
this workflow. Ordinary merge rules remain authoritative at the merge request.

Adapted from hongyime/smucourses (.github/scripts/checked-bot-merge.py):
data-sync allowlist is this repo's data outputs, and an additional guard
refuses data-sync heads whose latest.json has fewer than MIN_PRODUCTS
products, so a smoke dry-run can never overwrite the full catalogue.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

BOTS = {
    'dependabot': {'dependabot[bot]'},
    'other': {'snyk-bot', 'sourcery-ai[bot]', 'deepsource-autofix[bot]', 'copilot-swe-agent[bot]'},
    'data-sync': set(),
}

DATA_SYNC_PREFIX = 'data-sync/'
ALLOWED_DATA_FILES = {'data/latest.json', 'data/stores.json', 'data/history.jsonl', 'data/store-stock.json'}
MIN_PRODUCTS = 500
REQUIRED_BY_GROUP = {'data-sync': ('Build', 'Vercel')}


def required_contexts(contexts, group):
    """Protection contexts, falling back to the group's required checks.

    Repos without classic branch protection (protection API 404) report no
    contexts; the decision still requires the group's checks to pass on the
    exact head, so this stays fail-closed.
    """
    wanted = REQUIRED_BY_GROUP.get(group, ('Build',))
    return list(contexts) if contexts else list(wanted)


def is_data_path(filename):
    return filename in ALLOWED_DATA_FILES or (
        filename.startswith('data/checkpoint-') and filename.endswith('.jsonl')
    )


def run_bucket(run):
    if run.get('status') != 'completed':
        return {'bucket': 'pending', 'state': 'PENDING'}
    conclusion = run.get('conclusion')
    if conclusion in ('success', 'neutral'):
        return {'bucket': 'pass', 'state': 'SUCCESS'}
    if conclusion == 'skipped':
        return {'bucket': 'skipping', 'state': 'SKIPPED'}
    return {'bucket': 'fail', 'state': 'FAILURE'}


def status_bucket(status):
    state = status.get('state')
    if state == 'success':
        return {'bucket': 'pass', 'state': 'SUCCESS'}
    if state == 'pending':
        return {'bucket': 'pending', 'state': 'PENDING'}
    return {'bucket': 'fail', 'state': 'FAILURE'}


def decision(pr, required, checks, expected_head, allowed, group='other', files=None, latest_products=None):
    if pr.get('state') != 'open' or pr.get('draft'):
        return 'not an eligible open bot PR'
    if group != 'data-sync' and pr.get('user', {}).get('login') not in allowed:
        return 'not an eligible open bot PR'
    if pr.get('head', {}).get('repo', {}).get('full_name') != pr.get('base', {}).get('repo', {}).get('full_name'):
        return 'fork PR requires manual review'
    if pr.get('base', {}).get('ref') != pr.get('base', {}).get('repo', {}).get('default_branch'):
        return 'not targeting the default branch'
    if group == 'data-sync':
        if not pr.get('head', {}).get('ref', '').startswith(DATA_SYNC_PREFIX):
            return 'not a data-sync branch'
        if files is None or any(not is_data_path(f) for f in files):
            return 'data-sync PR touches non-data paths'
        if latest_products is not None and latest_products < MIN_PRODUCTS:
            return 'catalogue below minimum size; refused'
    if pr.get('head', {}).get('sha') != expected_head:
        return 'PR head changed'
    if pr.get('mergeable') is not True or pr.get('mergeable_state') != 'clean':
        return 'mergeability or repository rules are not satisfied'
    wanted = REQUIRED_BY_GROUP.get(group, ('Build',))
    required_names = [c.get('name') for c in required]
    if not required or any(w not in required_names for w in wanted):
        return 'a required Build Check / Build result is missing'
    if any(c.get('bucket') != 'pass' for c in required):
        return 'required checks have not all passed'
    if not checks or any(c.get('bucket') not in {'pass', 'skipping'} for c in checks):
        return 'other checks are unfinished or unsuccessful'
    def successful(name):
        return any(c.get('name') == name and c.get('state') == 'SUCCESS' for c in checks)
    if any(not successful(w) for w in wanted):
        return 'a required check has no successful result on the current head'
    return None


def gh(*args, checks=False):
    result = subprocess.run(['gh', *args], capture_output=True, text=True, timeout=45, check=False)
    # gh pr checks uses 8 for pending and 1 for failed checks. Its JSON is still
    # evaluated below. Missing/malformed output or API failures never pass.
    accepted = {0, 1, 8} if checks else {0}
    if result.returncode not in accepted:
        raise RuntimeError('GitHub request failed')
    return json.loads(result.stdout)


def gh_pages(endpoint):
    items = []
    page = 1
    while True:
        sep = '&' if '?' in endpoint else '?'
        batch = gh('api', f'{endpoint}{sep}per_page=100&page={page}')
        if not isinstance(batch, list):
            raise RuntimeError('GitHub request failed')
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def fetch_latest_products(repo, ref):
    """Product count in data/latest.json at ref; raises on any failure (fail-closed).

    Uses the raw media type: the Contents API inline base64 form caps at
    1 MB and latest.json is ~7 MB (encoding comes back "none").
    """
    data = gh('api', '-H', 'Accept: application/vnd.github.raw',
              f'repos/{repo}/contents/data/latest.json?ref={ref}')
    products = data.get('products') if isinstance(data, dict) else None
    if not isinstance(products, list):
        raise RuntimeError('latest.json has no products list')
    return len(products)


def inspect_and_merge(repo, number, allowed, event_head=None, dry_run=False, group='other'):
    endpoint = f'repos/{repo}/pulls/{number}'
    pr = gh('api', endpoint)
    head = pr['head']['sha']
    files = None
    latest_products = None
    if group == 'data-sync':
        files = [f['filename'] for f in gh_pages(f'{endpoint}/files')]
        try:
            latest_products = fetch_latest_products(repo, head)
        except (RuntimeError, ValueError, KeyError, TypeError):
            return 'could not verify catalogue size; refused'
        if latest_products < MIN_PRODUCTS:
            return 'catalogue below minimum size; refused'
    preliminary = decision(pr, [], [], event_head or head, allowed, group=group, files=files,
                           latest_products=latest_products)
    if preliminary != 'a required Build Check / Build result is missing':
        return preliminary
    try:
        protection = gh('api', f'repos/{repo}/branches/{pr["base"]["ref"]}/protection')
        contexts = (protection.get('required_status_checks') or {}).get('contexts') or []
    except RuntimeError:
        contexts = []
    contexts = required_contexts(contexts, group)
    runs = gh('api', f'repos/{repo}/commits/{head}/check-runs?per_page=100')
    combined = gh('api', f'repos/{repo}/commits/{head}/status')
    by_name = {}
    for run in runs.get('check_runs', []):
        by_name[run['name']] = {'name': run['name'], **run_bucket(run)}
    for status in combined.get('statuses', []):
        by_name.setdefault(status['context'], {'name': status['context'], **status_bucket(status)})
    checks = list(by_name.values())
    required = [{'name': c, 'bucket': by_name.get(c, {}).get('bucket', 'pending')} for c in contexts]
    reason = decision(pr, required, checks, head, allowed, group=group, files=files,
                      latest_products=latest_products)
    if reason:
        return reason
    # Fetch metadata again after the potentially multi-request check lookup.
    latest = gh('api', endpoint)
    reason = decision(latest, required, checks, head, allowed, group=group, files=files,
                      latest_products=latest_products)
    if reason:
        return reason
    if dry_run:
        return 'eligible (dry run; no merge requested)'
    # REST enforces the exact head SHA and normal branch rules. No admin bypass
    # or queued auto-merge; a refusal leaves the PR open.
    result = gh('api', '--method', 'PUT', f'{endpoint}/merge', '-f', 'merge_method=squash', '-f', f'sha={head}')
    return 'merged checked head' if result.get('merged') is True else 'merge refused; PR left open'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--group', choices=BOTS, required=True)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--pr', type=int, default=None, help='inspect one PR number instead of scanning')
    args = parser.parse_args()
    repo = os.environ['GITHUB_REPOSITORY']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Invalid repository')
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
    event_head = event.get('workflow_run', {}).get('head_sha') or event.get('sha')
    if args.pr:
        candidates = [{'number': args.pr}]
    else:
        candidates = gh_pages(f'repos/{repo}/pulls?state=open')
    for pr in candidates:
        if not args.pr:
            candidate = (pr['head']['ref'].startswith(DATA_SYNC_PREFIX) if args.group == 'data-sync'
                         else pr['user']['login'] in BOTS[args.group])
            if not candidate or (event_head and pr['head']['sha'] != event_head):
                continue
        try:
            outcome = inspect_and_merge(repo, pr['number'], BOTS[args.group], event_head, args.dry_run, group=args.group)
        except (RuntimeError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            outcome = 'check lookup failed or returned incomplete data; PR left open'
        print(f"PR #{pr['number']}: {outcome}")


if __name__ == '__main__':
    main()
