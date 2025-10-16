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

def get_git_info(repo_path):
    """
    Get the remote URL, last commit timestamp, and last commit message for a Git repository.
    """

    git_info = {
        'local_path': repo_path,
        'remote_url': 'None',
        'remote_canonical': 'None',
        'last_commit_timestamp': 'None',
        'last_commit_message': 'None',
    }

    repo = Repo(repo_path)
    try:
        remote = repo.remote()
        git_info['remote_url'] = remote.url
        canonical = remote.url
        canonical = canonical.replace('ssh://git@github.com/', 'github.com/')
        canonical = canonical.replace('git@github.com:', 'github.com/')
        canonical = canonical.replace('https://', '')
        canonical = remove_suffix(canonical, '.git')

        git_info['remote_canonical'] = canonical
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

def find_git_repos(search_dir):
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


def _filter_all(git_info):
    return True

def _filter_mine(git_info):
    if config['github_username'] in git_info['remote_url']:
        return True
    if git_info['remote_url'] is None:
        return True
    return False

language_concise_map = {
    'JavaScript': 'js',
    'OpenSCAD': 'scad',
    'POV-Ray SDL': 'povray',
}

# @iex
def list_local_repos(search_dir=".", filterfunc=None):
    """
    Main function to find Git repositories and print their info.
    """

    max_msg_len = 100 # TODO check terminal width
    
    filterfunc = filterfunc or _filter_all

    # TODO: print in a table
    # TODO: web frontend for table view

    git_repos = find_git_repos(search_dir)

    if not git_repos:
        print(f"No Git repositories found in {search_dir}")
        return

    infos = [get_git_info(repo_path) for repo_path in git_repos]
    filtered_infos = [info for info in infos if filterfunc(info)]
    filtered_infos.sort(key=lambda x: x['last_commit_timestamp'])

    remote_repos = get_github_repos_from_api(config['github_username'])
    remote_map = {f"github.com/{rr['full_name']}": rr for rr in remote_repos}
    # count number of keys in remote_map that are present in infos['remote_url']
    local_canonicals = [x['remote_canonical'] for x in infos]
    remotes_that_are_local = [v for k,v in remote_map.items() if k in local_canonicals]
    remotes_that_are_not_local = [v for k,v in remote_map.items() if k not in local_canonicals]

    print('%d/%d repos in %s (filterfunc=%s)' % (len(filtered_infos), len(git_repos), search_dir, filterfunc.__name__))
    print('%d/%d repos on github have local copies' % (len(remotes_that_are_local), len(remote_repos)))

    # for r in remotes_that_are_not_local:
    #     print('%5s %s' % (r['fork'], r['full_name']))
    #     if r['fork']:
    #         from pprint import pprint
    #         pprint(r)

    print('idx  %10s %12s %4s %20s %-50s %-60s   %s' % ('date', 'status', 'todo', 'details', 'local', 'remote', 'last commit message'))
    print('-'*100)
    for n, git_info in enumerate(filtered_infos):
        path_short = git_info['local_path'][len(search_dir)+1:]
        date_short = git_info['last_commit_timestamp'][0:10]

        remote_url = git_info['remote_canonical']
        remote_repo = remote_map.get(remote_url, None)
        details_str = '(no remote)'
        if remote_repo:
            language_str = language_concise_map.get(remote_repo['language'], remote_repo['language'])
            private_str = 'private' if remote_repo['private'] else 'public'
            owner_str = 'mine' if remote_repo['owner']['login'] == config['github_username'] else 'other'
            details_str = '%s/%s/%s' % (language_str, private_str, owner_str)

        msg = git_info['last_commit_message']
        if len(msg) > max_msg_len:
            msg = msg[:max_msg_len] + '...'
        print('%3d. %s %12s %4s %20s %-50s %-60s   %s' % (n, date_short, git_info['diff_summary'], git_info['num_todos'], details_str, path_short, remote_url, msg))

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
    # TODO figure out what the corresponding local dir is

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
        # filterfunc = _filter_all
        filterfunc = _filter_mine
        list_local_repos(search_directory, filterfunc)


if __name__ == '__main__':
    main()