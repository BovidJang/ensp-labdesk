from ensp_labdesk import review
from tests.test_plan import approved_child
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ensp_labdesk import journal, plan, report, server, storage, topo, ui_layout


class StorageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.agent = Path(temp.name).resolve()
        self.labs = self.agent / "labs"
        self.project = self.agent / "ensp-labdesk"
        self.project.mkdir()
        for patch in (mock.patch.object(storage, "PROJECT", self.project),
                      mock.patch.dict(os.environ, ENSP_WORKSPACE=str(self.labs))):
            patch.start()
            self.addCleanup(patch.stop)

    def test_new_task_outputs_share_a_directory(self):
        ref = server.plan_reference("office.topo", "graph LR; A", "office", [], "test")
        folder = self.labs / "office"
        path = folder / "office.topo"
        self.assertEqual(Path(ref["taskDir"]), folder)
        self.assertEqual(Path(ref["topo"]), path)
        self.assertEqual(server._path(ref["topo"]), path)
        with mock.patch.object(review, "launch", return_value=approved_child()):
            server.plan_review("office.topo", ref["taskId"])
        server.plan_confirm("office.topo", ref["taskId"], True)
        server.topo_create("office.topo", ref["taskId"])
        journal.append(path, "start")
        report.write(path, problems=[])
        ui_layout.save_buttons(folder, {})
        self.assertEqual({f.name for f in folder.iterdir()}, {
            "office.topo", "office.plan.json", "office.journal.jsonl", "office.report.html",
            "office.preview.html", "ui-buttons.json",
        })
        self.assertEqual(list(self.labs.iterdir()), [folder])
        self.assertEqual(list(self.project.iterdir()), [])

    def test_existing_and_explicit_subfolder_paths_are_stable(self):
        self.labs.mkdir()
        legacy = self.labs / "existing.topo"
        legacy.touch()
        self.assertEqual(server._path(legacy.name), legacy)
        self.assertEqual(server._path("custom/other.topo"), self.labs / "custom/other.topo")
        self.assertFalse((self.labs / "custom").exists())

    def test_default_root_follows_agent_even_when_started_in_repo(self):
        os.environ.pop("ENSP_WORKSPACE")
        for cwd in (self.agent, self.project, self.project / "src", self.labs):
            with self.subTest(cwd=cwd), mock.patch.object(Path, "cwd", return_value=cwd):
                self.assertEqual(storage.workspace(), self.labs)

    def test_overlap_and_escape_are_rejected_before_creating_files(self):
        for root in (self.agent, self.project, self.project / ".tmp"):
            with self.subTest(root=root), mock.patch.dict(os.environ, ENSP_WORKSPACE=str(root)):
                with self.assertRaises(RuntimeError):
                    server._path("test.topo")
        for name in ("../outside.topo", str(self.project / "x.topo"), "bad.txt", "...topo"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                server._path(name)
        self.assertFalse(self.labs.exists())
        self.assertEqual(list(self.project.iterdir()), [])

    def test_direct_writers_reject_mcp_paths(self):
        path = self.project / "bad.topo"
        for write in (lambda: topo.create(path), lambda: journal.append(path, "start"),
                      lambda: plan.write_reference(path, "graph LR; A", "test", [], "test", "id"),
                      lambda: ui_layout.save_buttons(self.project, {})):
            with self.assertRaises(ValueError):
                write()
        self.assertEqual(list(self.project.iterdir()), [])

    def test_external_directory_link_cannot_redirect_a_task(self):
        self.labs.mkdir()
        try:
            (self.labs / "alias").symlink_to(self.project, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        with self.assertRaises(ValueError):
            server.plan_reference("alias.topo", "graph LR; A", "test", [], "test")
        self.assertEqual(list(self.project.iterdir()), [])

    def test_derived_output_links_cannot_overwrite_other_files(self):
        self.labs.mkdir()
        protected = self.project / "protected.txt"
        protected.write_text("unchanged", encoding="utf-8")
        path = self.labs / "old.topo"
        topo.create(path)
        for suffix, write in [
            (".topo.tmp", lambda: topo.create(path)),
            (".journal.jsonl", lambda: journal.append(path, "start")),
            (".report.html", lambda: report.write(path, problems=[])),
            (".preview.html", lambda: plan.write_reference(path, "A", "test", [], "test", "id")),
            (".plan.json", lambda: plan.write_reference(path, "A", "test", [], "test", "id")),
        ]:
            with self.subTest(suffix=suffix):
                link = path.with_suffix(suffix)
                link.hardlink_to(protected)
                with self.assertRaises(ValueError):
                    write()
                self.assertEqual(protected.read_text(encoding="utf-8"), "unchanged")
                link.unlink()

    def test_runtime_directs_relative_and_temporary_outputs_outside_mcp(self):
        self.addCleanup(os.chdir, Path.cwd())
        with mock.patch.object(tempfile, "tempdir"), mock.patch.object(sys, "dont_write_bytecode"):
            storage.configure_runtime()
            self.assertEqual(Path.cwd(), self.labs)
            self.assertEqual(Path(tempfile.gettempdir()), self.labs)
            self.assertTrue(sys.dont_write_bytecode)
            for key in ("TMP", "TEMP", "TMPDIR"):
                self.assertEqual(Path(os.environ[key]), self.labs)


if __name__ == "__main__":
    unittest.main()
