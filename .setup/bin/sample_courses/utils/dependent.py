"""
This file contains functions that are dependent on other functions in Utils
and the functions in this file should not be used in any other files in Utils.
This is done to avoid circular imports.

This file contains an:
    import from create_or_generate with functions:
        add_to_group
        commit_submission_to_repo
"""

import os
import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from sample_courses import SUBMITTY_DATA_DIR
from sample_courses.utils.create_or_generate import create_gradeable_submission, create_group


def add_to_group(group, user_id) -> None:
    """
    Adds the user to the specified group, creating the group if it does not exist.
    :param group:
    :param user_id:
    """
    create_group(group)
    os.system(f"usermod -a -G {group} {user_id}")


def replace_vcs_submission(sources, destination: Path, previous_files: set[Path]) -> set[Path]:
    """Replace the previous sample files, keeping unrelated files in the repository."""
    with TemporaryDirectory() as staging:
        # Expand all sources in order so each version has its own complete file list.
        for source in sources:
            create_gradeable_submission(source, staging)
        files = {p.relative_to(staging) for p in Path(staging).rglob("*") if p.is_file()}

        for name in previous_files - files:
            path = destination / name
            path.unlink(missing_ok=True)
            parent = path.parent
            while parent != destination and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent

        for name in files:
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(staging) / name, target)
        return files


def commit_submission_to_repo(
    user_id, sources, repo_path, vcs_subdirectory, previous_files
) -> set[Path]:
    """Commit one sample version and return its files relative to the submission directory."""

    def run_git(command):
        # Do not advance the file list if the version was not saved successfully.
        if os.system(f"su -c 'git {command}' submitty_daemon") != 0:
            raise RuntimeError(f"Failed to {command.split()[0]} sample submission for {repo_path}")

    with TemporaryDirectory() as temp_dir, ExitStack() as stack:
        stack.callback(os.chdir, os.getcwd())
        os.chdir(temp_dir)
        os.system("chown -R submitty_daemon " + temp_dir)
        run_git(f"clone {SUBMITTY_DATA_DIR}/vcs/git/{repo_path}")
        os.chdir(os.path.join(temp_dir, user_id))
        run_git("checkout main")
        run_git("pull")
        destination = Path.cwd() / vcs_subdirectory.lstrip("/")
        files = replace_vcs_submission(sources, destination, previous_files)
        os.system("chown -R submitty_daemon " + temp_dir)
        run_git("add --all")
        run_git("config user.email user@example.com")
        run_git("config user.name username")
        run_git(
            'commit -a --allow-empty -m "adding submission files" '
            '--author="username <user@example.com>"'
        )
        run_git("push")
        return files
