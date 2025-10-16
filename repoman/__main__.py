#!/home/alan/venvs/default/bin/python
#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

from git import Repo # pip install gitpython

try:
    import requests
except:
    print('cant import requests')

from ipdb import iex, set_trace as db


config = {
    'github_username': 'alanbernstein',
    'default_search_path': '~/d/src',
    # 'default_search_path': '~/d/src/py',
    'cache_base_path': '~/.cache',
    'cache_age_limit_days': 30,
}

default_search_path = os.path.expanduser(config['default_search_path'])

def get_local_git_info(repo_path):
    # given:
    # - local path containing a git repository
    # create a new internal repo_info dict representation of the repository.
    # this function should generate as much detail as possible from the local repo.
    """
    Get the remote URL, last commit timestamp, and last commit message for a Git repository.
    """

    git_info = {
        'local_path': repo_path,
        'remote_url': None,
        'remote_canonical': None,
        'last_commit_timestamp': None,
        'last_commit_message': None,
    }

    repo = Repo(repo_path)
    try:
        remote = repo.remote()
        git_info['remote_url'] = remote.url
        git_info['remote_canonical'] = canonicalize_remote(remote.url)
    except:
        pass

    try:
        commit = repo.commit()
        git_info['last_commit_epoch'] = commit.committed_date
        git_info['last_commit_message'] = commit.message.strip().replace('\n', ' ')
        git_info['last_commit_timestamp'] = commit.committed_datetime.strftime('%Y-%m-%d')
    except:
        pass

    #git_info['num_modified'] = len([item.a_path for item in repo.index.diff(None)])
    #git_info['num_untracked'] = len(repo.untracked_files)

    diff_summary = repo.git.diff('--shortstat')  # ' 1 file changed, 0 insertions(+), 0 deletions(-)'
    if not diff_summary:
        git_info['diff_summary'] = '(clean)'
    else:

        match1 = re.search(r'(?P<files>\d+)\s+files?\s+changed', diff_summary)
        changed = 0
        if match1:
            changed = int(match1.groups()[0])

        match2 = re.search(r'(?P<ins>\d+)\s+insertions?\(\+\)', diff_summary)
        insertions = 0
        if match2:
            insertions = int(match2.groups()[0] or 0)

        match3 = re.search(r'(?P<del>\d+)\s+deletions?\(-\)', diff_summary)
        deletions = 0
        if match3:
            deletions = int(match3.groups()[0] or 0)

        git_info['diff_summary'] = f'{changed}/{insertions}+/{deletions}-'

    git_info['num_todos'] = get_todos(repo_path)

    return git_info


def canonicalize_remote(url):
    canonical = url
    canonical = canonical.replace('ssh://git@github.com/', 'github.com/')
    canonical = canonical.replace('git@github.com:', 'github.com/')
    canonical = canonical.replace('https://', '')
    canonical = remove_suffix(canonical, '.git')
    return canonical


def info_dict_from_remote(remote_repo):
    # given:
    # - remote_repo object from github API
    # translate the API response object to the internal repo_info dict representation.
    # this means this function should handle fields that are present in both the API response and the internal dict representation

    git_info = {
        # to match the local info
        'local_path': None,
        'local_path_short': None,
        'remote_url': remote_repo['ssh_url'],
        'remote_canonical': canonicalize_remote(remote_repo['ssh_url']),
        'last_commit_timestamp': remote_repo['pushed_at'][:10],
        'last_commit_message': None,
        'diff_summary': None,
        'num_todos': None,
    }
    return git_info


def get_todos(repo_path):
    """
    Count the number of TODO comments in the repository.
    """
    todo_count = 0
    try:
        result = subprocess.run(
            ['git', 'grep', '-i', 'TODO'],
            cwd=repo_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        if result.returncode == 0:
            todo_count = len(result.stdout.strip().split('\n'))
    except Exception as e:
        print(f"Error counting TODOs in {repo_path}: {e}")
    return todo_count

def find_local_git_repos(search_dir):
    """
    Find all directories under the search directory that are Git repositories.
    """
    git_repos = []

    # Walk through the directory tree
    for root, dirs, files in os.walk(search_dir):
        if ".git" in dirs:
            git_repos.append(root)

    return git_repos


def remove_suffix(s, suffix):
    if s.endswith(suffix):
        return s[:-len(suffix)]
    return s


def _filter_all(repo_info):
    return True

def _filter_mine(repo_info):
    if repo_info['remote_url'] is None:
        return True
    if config['github_username'] in repo_info['remote_url']:
        return True
    return False

language_concise_map = {
    'JavaScript': 'js',
    'OpenSCAD': 'scad',
    'POV-Ray SDL': 'povray',
    'Emacs Lisp': 'elisp',
}

def add_github_details(repo_info, remote_repo):
    # given:
    # - info dict (repo_info)
    # - remote_repo object from github API
    # add a few interesting details from github API response to the info dict.
    # this means this function should only handle fields that are only available from the github API
    details_str = '(no public remote)'
    if remote_repo:
        repo_info['homepage'] = remote_repo['homepage']
        repo_info['fork'] = remote_repo['fork']

        language_str = language_concise_map.get(remote_repo['language'], remote_repo['language'])
        private_str = 'private' if remote_repo['private'] else 'public'
        owner_str = 'mine' if remote_repo['owner']['login'] == config['github_username'] else 'other'
        details_str = '%s/%s/%s' % (language_str, private_str, owner_str)
        repo_info['lang'] = language_str
        repo_info['private'] = private_str
        repo_info['owner_str'] = owner_str
    repo_info['details_str'] = details_str

    return repo_info

# @iex
def list_repos(search_dir=".", filterfunc=None):
    """
    Main function to find Git repositories and print their info.
    """
    filterfunc = filterfunc or _filter_all

    # TODO: print in a table
    # TODO: web frontend for table view

    local_git_repos = find_local_git_repos(search_dir)

    if not local_git_repos:
        print(f"No Git repositories found in {search_dir}")
        return

    local_infos = [get_local_git_info(repo_path) for repo_path in local_git_repos]
    # here can go a filtering step in case there are local repos we don't want to match with remotes
    infos = local_infos

    remote_repos = get_github_repos_from_api(config['github_username'])
    remote_map = {f"github.com/{rr['full_name']}": rr for rr in remote_repos}
    # count number of keys in remote_map that are present in infos['remote_url']
    local_canonicals = [x['remote_canonical'] for x in infos]
    remotes_that_are_local = [v for k,v in remote_map.items() if k in local_canonicals]
    remotes_that_are_not_local = [v for k,v in remote_map.items() if k not in local_canonicals]

    # add github-api details to local repo dicts
    for n, repo_info in enumerate(infos):
        repo_info['local_path_short'] = None
        if repo_info['local_path']:
            repo_info['local_path_short'] = repo_info['local_path'][len(search_dir)+1:]

        remote_url = repo_info['remote_canonical']
        remote_repo = remote_map.get(remote_url, None)
        repo_info = add_github_details(repo_info, remote_repo)

    # create repo dicts from github-api objects
    for n, repo in enumerate(remotes_that_are_not_local):
        info = info_dict_from_remote(repo)
        info = add_github_details(info, repo)
        infos.append(info)

    filtered_infos = [info for info in infos if filterfunc(info)]
    filtered_infos.sort(key=lambda x: x['last_commit_timestamp'])

    print('%d/%d repos in %s (filterfunc=%s)' % (len(filtered_infos), len(infos), search_dir, filterfunc.__name__))
    print('%d/%d public github repos have local copies' % (len(remotes_that_are_local), len(remote_repos)))

    return filtered_infos

def print_repos_basic(repo_infos):
    max_msg_len = 100 # TODO check terminal width
    print('idx  %10s %12s %4s %20s %-50s %-60s   %s' % ('date', 'status', 'todo', 'details', 'local', 'remote', 'last commit message'))
    print('-'*100)
    for n, r in enumerate(repo_infos):
        msg = r['last_commit_message']
        if msg and len(msg) > max_msg_len:
            msg = msg[:max_msg_len] + '...'
        print('%3d. %s %12s %4s %20s %-50s %-60s   %s' % (n, r['last_commit_timestamp'], r['diff_summary'], r['num_todos'], r['details_str'], r['local_path_short'], r['remote_canonical'], msg))


def get_github_repos_from_api(username):
    """
    Fetches a list of all public GitHub repositories for a given user.
    """
    url = f"https://api.github.com/users/{username}/repos"
    repos = []
    page = 1
    # TODO: list number of issues

    while True:
        # Send a GET request to the GitHub API for the given user and page
        response = requests.get(url, params={"page": page, "per_page": 100})

        # Check if the request was successful
        if response.status_code != 200:
            print(f"Failed to fetch repositories: {response.status_code}")
            return []

        # Get the list of repositories from the response
        data = response.json()

        # If no more repositories are found, break the loop
        if not data:
            break

        repos.extend(data)
        page += 1

    return repos

def list_github_repos():
    # TODO refresh cache on timer
    # TODO get private repos

    refresh = False

    # Fetch the list of repositories for the user
    cache_dir = os.path.expanduser(config['cache_path'] + '/github/repos')
    cache_path = '%s/%s.json' % (cache_dir, config['github_username'])
    os.makedirs(cache_dir, exist_ok=True)

    if not os.path.exists(cache_path):
        refresh = True
    else:
        now = time.time()
        mtime = os.path.getmtime(cache_path)
        age_seconds = now - mtime
        age_days = age_seconds/(60*60*24)
        if age_days > config['cache_age_limit_days']:
            refresh = True

    if refresh:
        repos = get_github_repos_from_api(config['github_username'])
        if not repos:
            print(f"No repositories found for user '{config['github_username']}'.")
            return
        print('writing github repos to cache %s' % cache_path)
        with open(cache_path, 'w') as f:
            json.dump(repos, f)
    else:
        print('reading github repos from cache %s' % cache_path)
        with open(cache_path, 'r') as f:
            repos = json.load(f)

    print('%d repos for github.com/%s' % (len(repos), config['github_username']))

    attrs = ['archived', 'created_at', 'fork', 'has_issues', 'language', 'private', 'pushed_at', 'visibility']

    print('%-60s %-60s %-12s %-6s %s' % ('name', 'url', 'language', 'fork', 'description'))
    print('-'*100)
    for repo in repos:
        owner_username = repo['owner']['login']
        name = repo["name"]
        url = repo["html_url"]
        description = repo["description"] or "No description provided"
        if repo['fork']:
            continue
        print('%-60s %-60s %-12s %-6s %s' % (name, url, repo['language'], repo['fork'], description))
        # db()

@iex
def main():
    # Specify the directory to search for Git repositories (default is current directory)
    search_directory = default_search_path
    if len(sys.argv) > 1:
        search_directory = sys.argv[1]

    if search_directory == 'github':
        list_github_repos()
    else:
        # view ideas:
        # - local and not remote (stuff i'm tracking but haven't uploaded - could exist as a private github repo)
        # - local and not mine (misc stuff cloned locally)
        # - remote and not local (stuff i've forked but haven't cloned)
        # - remote and not mine (stuff i've forked)
        # filterfunc = _filter_all
        filterfunc = _filter_mine
        repos = list_repos(search_directory, filterfunc)
        print_repos_basic(repos)


if __name__ == '__main__':
    main()