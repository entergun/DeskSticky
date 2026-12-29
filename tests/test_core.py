"""核心逻辑测试（不依赖界面）：事项流转、存储、配置、AI 解析、版本比较。

运行：PYTHONPATH=src python -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from desksticky.ai.service import AIService, parse_lines  # noqa: E402
from desksticky.config import AIConfig, AppConfig  # noqa: E402
from desksticky.models import STATUS_ACTIVE, STATUS_ARCHIVED, STATUS_DONE, Task  # noqa: E402
from desksticky.storage import TaskStore  # noqa: E402
from desksticky.updater import parse_version  # noqa: E402


class TaskFlowTest(unittest.TestCase):
    def test_complete_archive_restore(self):
        task = Task(title="写周报")
        task.complete()
        self.assertEqual(task.status, STATUS_DONE)
        self.assertIsNotNone(task.completed_at)
        task.archive()
        self.assertEqual(task.status, STATUS_ARCHIVED)
        task.restore()  # 完成过 -> 回已完成
        self.assertEqual(task.status, STATUS_DONE)
        task.reopen()
        self.assertEqual(task.status, STATUS_ACTIVE)
        self.assertIsNone(task.completed_at)

    def test_restore_unfinished_goes_back_to_active(self):
        task = Task(title="想法")
        task.archive()
        task.restore()
        self.assertEqual(task.status, STATUS_ACTIVE)

    def test_from_dict_tolerates_unknown_fields(self):
        task = Task.from_dict({"title": "x", "future_field": 123, "status": "bogus"})
        self.assertEqual(task.title, "x")
        self.assertEqual(task.status, STATUS_ACTIVE)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "tasks.json"
        self.store = TaskStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_crud_and_persistence(self):
        a = self.store.add("普通事项")
        b = self.store.add("紧急事项", priority=2)
        self.assertEqual([t.id for t in self.store.list(STATUS_ACTIVE)], [b.id, a.id])
        b.complete()
        self.store.update(b)
        reloaded = TaskStore(self.path)
        self.assertEqual(reloaded.counts()[STATUS_DONE], 1)
        self.assertTrue(reloaded.delete(a.id))
        self.assertFalse(reloaded.delete(a.id))

    def test_archive_all_done_and_search(self):
        self.store.add("买螺丝", tags=["采购"])
        done = self.store.add("已完成的事")
        done.complete()
        self.store.update(done)
        self.assertEqual(self.store.archive_all_done(), 1)
        self.assertEqual(self.store.counts()[STATUS_ARCHIVED], 1)
        self.assertEqual(len(self.store.list(search="采购")), 1)

    def test_export_import_merge(self):
        self.store.add("事项一")
        export_path = Path(self.tmp.name) / "export.json"
        self.store.export_to(export_path)
        other = TaskStore(Path(self.tmp.name) / "other.json")
        self.assertEqual(other.import_from(export_path), 1)
        self.assertEqual(other.import_from(export_path), 1)  # 同 id 合并，不重复
        self.assertEqual(len(other.list()), 1)


class ConfigTest(unittest.TestCase):
    def test_roundtrip_and_env_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = AppConfig(theme="dark", opacity=0.8)
            cfg.ai.model = "some-model"
            cfg.save(path)
            loaded = AppConfig.load(path)
            self.assertEqual(loaded.theme, "dark")
            self.assertEqual(loaded.ai.model, "some-model")
            os.environ["DESKSTICKY_AI_KEY"] = "env-key"
            try:
                self.assertEqual(loaded.ai.resolved_api_key(), "env-key")
            finally:
                del os.environ["DESKSTICKY_AI_KEY"]


class AITest(unittest.TestCase):
    def test_mock_breakdown(self):
        service = AIService(AIConfig(mock=True))
        lines = service.breakdown(Task(title="做一个机器人关节"))
        self.assertGreaterEqual(len(lines), 3)

    def test_parse_lines_strips_numbering(self):
        reply = "1. 第一步\n- 第二步\n\n3、第三步"
        self.assertEqual(parse_lines(reply), ["第一步", "第二步", "第三步"])

    def test_unconfigured_raises(self):
        from desksticky.ai import AINotConfigured

        with self.assertRaises(AINotConfigured):
            AIService(AIConfig()).test_connection()


class CategoryTest(unittest.TestCase):
    def test_task_category_roundtrip_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TaskStore(Path(tmp) / "tasks.json")
            store.add("查机器人关节资料", category="查资料")
            store.add("普通事项")
            self.assertEqual(len(store.list(search="查资料")), 1)
            reloaded = TaskStore(Path(tmp) / "tasks.json")
            self.assertEqual(reloaded.list()[0].category, "查资料")

    def test_config_categories_and_bg_roundtrip(self):
        from desksticky.config import Category

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = AppConfig(bg_color="#DDEEFF")
            cfg.categories = [Category("长期事项", "#6C5CE7"), Category("自定义", "#123456")]
            cfg.save(path)
            loaded = AppConfig.load(path)
            self.assertEqual(loaded.bg_color, "#DDEEFF")
            self.assertEqual(loaded.category_color("自定义"), "#123456")
            self.assertEqual(loaded.category_color("不存在"), "")

    def test_default_categories_exist(self):
        names = [c.name for c in AppConfig().categories]
        self.assertIn("长期事项", names)
        self.assertIn("查资料", names)


class UpdaterTest(unittest.TestCase):
    def test_parse_version(self):
        self.assertGreater(parse_version("v0.2.0"), parse_version("0.1.9"))
        self.assertEqual(parse_version("1.0"), (1, 0))


if __name__ == "__main__":
    unittest.main()
