import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch
from zipfile import ZipFile

SETUP = Path(__file__).resolve().parents[1]
SAMPLES = SETUP.parent / "more_autograding_examples" / "vcs_submissions" / "submissions"

# Skip the setup CLI and database configuration when importing the real sample helpers.
sample_courses = ModuleType("sample_courses")
sample_courses.__path__ = [str(SETUP / "bin" / "sample_courses")]
sample_courses.SUBMITTY_DATA_DIR = sample_courses.SETUP_DATA_PATH = sample_courses.yaml = None
with patch.dict(sys.modules, sample_courses=sample_courses):
    from sample_courses.utils.dependent import commit_submission_to_repo, replace_vcs_submission


class TestVcsSubmission(unittest.TestCase):
    def test_replaces_only_the_previous_version(self):
        a = str(SAMPLES / "submission_a.zip")
        d = str(SAMPLES / "submission_d.zip")
        for subdirectory in ("", "src"):
            with self.subTest(subdirectory=subdirectory), TemporaryDirectory() as temp:
                repo = Path(temp)
                destination = repo / subdirectory
                destination.mkdir(exist_ok=True)
                (repo / ".git").mkdir()
                keep = {repo / ".git/HEAD", repo / "README", destination / "keep.txt"}
                for path in keep:
                    path.write_text("unchanged")

                previous_files = set()
                for sources in ([a], [d], [a], [a], [a, d], [d]):
                    previous_files = replace_vcs_submission(sources, destination, previous_files)
                    expected = {}
                    for source in sources:
                        with ZipFile(source) as archive:
                            for name in archive.namelist():
                                expected[destination / name] = archive.read(name)

                    self.assertEqual(previous_files, {p.relative_to(destination) for p in expected})
                    actual = {path for path in repo.rglob("*") if path.is_file()}
                    self.assertEqual(actual, keep | expected.keys())
                    for path in keep:
                        self.assertEqual(path.read_text(), "unchanged")
                    for path, contents in expected.items():
                        self.assertEqual(path.read_bytes(), contents)

    def test_sources_overlay_in_order_within_one_version(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            destination = root / "repo"
            first, second = root / "first.zip", root / "second.zip"
            for archive in (first, second):
                with ZipFile(archive, "w") as output:
                    output.writestr("nested/shared.txt", archive.name)

            previous_files = set()
            for earlier, later in ((first, second), (second, first)):
                previous_files = replace_vcs_submission(
                    [str(earlier), str(later)], destination, previous_files
                )
                self.assertEqual((destination / "nested/shared.txt").read_text(), later.name)

    def test_failed_clone_stops_the_version_and_restores_working_directory(self):
        original = Path.cwd()
        with patch("os.system", return_value=1), self.assertRaisesRegex(RuntimeError, "clone"):
            commit_submission_to_repo("student", [], "course/student", "", set())
        self.assertEqual(Path.cwd(), original)
