"""Entirely synthetic, including the installed-script integration test."""
from datetime import date
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'review'


def load(name):
    spec = importlib.util.spec_from_file_location(name, SOURCE / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


periods = load('periods')
ledger = load('ledger')


class PeriodTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = ledger.ROOT = Path(tmp.name).resolve()
        ledger.STORE = self.root / 'proposed'
        ledger.STORE.mkdir()
        ledger.TODAY = date(2024, 3, 1)
        self.config = self.root / 'config.json'
        self.config.write_text('{"start_date":"2024-02-01"}')
        self.inbox = self.root / 'inbox.md'
        self.inbox.write_text('2024-02-29 SECRET\n- 2024-02-29 secret@example.net\n2024-03-01 outside\n', encoding='utf8')
        self.record = dict(day='2024-02-29', coverage='private', issues=[], items=[])
        self.path = ledger.STORE / '2024-02-29.md'

    def report(self, period='day'):
        return periods.summarize(self.root, period, today=ledger.TODAY)

    def test_calendar(self):
        today = date(2024, 1, 1)
        self.assertEqual(periods.window('week', None, today), (date(2023, 12, 25), date(2023, 12, 31)))
        self.assertEqual(periods.window('month', None, today), (date(2023, 12, 1), date(2023, 12, 31)))
        for period, end in [('week', '2023-12-30'), ('month', '2023-12-30'), ('day', '2024-01-01'), ('day', '20231229')]:
            with self.assertRaises(ValueError):
                periods.window(period, end, today)

    def test_legacy_and_missing(self):
        self.config.unlink()
        self.assertEqual(len(self.report('month')['gaps']['missing']), 29)
        self.path.write_text('# 2024-02-29 工作复盘\n\n旧版摘要\n<!-- reviewed -->\n', encoding='utf8')
        self.assertTrue(self.report()['complete'])
        self.inbox.unlink()
        self.assertFalse(self.report()['complete'])

    def test_empty_and_bad_dates(self):
        for content in ['', '   ', '<!-- reviewed -->', '# 2024-02-28 工作复盘\n\nprivate\n<!-- reviewed -->']:
            self.path.write_text(content, encoding='utf8')
            self.assertFalse(self.report()['complete'])
        self.path.unlink()
        ledger.save(self.record)
        self.inbox.write_text('2024-02-28 outside\n2024-02-29   \n')
        self.assertEqual(self.report()['gaps']['empty'], ['2024-02-29'])

    def test_retry_and_range(self):
        ledger.save(dict(self.record, issues=['private']))
        self.assertEqual(self.report()['gaps']['partial'], ['2024-02-29'])
        ledger.save(self.record)
        self.assertTrue(self.report()['complete'])
        self.config.write_text('{"start_date":"2024-02-29"}')
        (ledger.STORE / '2024-02-28.md').write_bytes(b'\xff')
        data = self.report('month')
        self.assertEqual(len(data['gaps']['before_start']), 28)
        self.assertEqual(data['covered'], 1)
        self.assertEqual(data['notes'], 2)
        self.assertTrue(data['questions'])
        self.assertFalse((self.root / 'local').exists())

    def test_duplicate_conflict_privacy_and_age(self):
        ledger.save(dict(self.record, items=[dict(target='voice.md', topic='private', basis='hidden', change='sensitive', scope='person')]))
        source = self.path.read_text(encoding='utf8')
        (ledger.STORE / '2024-02-22.md').write_text(source.replace('02-29', '02-22').replace('0229', '0222'), encoding='utf8')
        self.path.write_text(source.replace('待审', '已拒绝 2024-02-29'), encoding='utf8')
        data = self.report('month')
        for key in ('stale', 'conflicts', 'duplicates', 'pending'):
            self.assertEqual(data[key], 1)
        for token in ('private', 'hidden', 'sensitive', 'person', 'voice.md', '20240229-01', 'SECRET', 'example.net', 'key '):
            self.assertNotIn(token, periods.render(data) + json.dumps(data))

    def test_install_and_save(self):
        script = self.root / 'review' / 'periods.py'
        script.parent.mkdir()
        shutil.copyfile(SOURCE / script.name, script)
        ledger.save(self.record)
        def run():
            cmd = [sys.executable, '-I', '-B', '-X', 'utf8', str(script), '--period', 'day', '--end', self.record['day'], '--apply', '--json']
            return self.root / json.loads(subprocess.check_output(cmd, cwd=self.root))['draft']
        first = run()
        original = first.read_bytes()
        self.assertEqual(first, run())
        self.inbox.write_text('')
        second = run()
        self.assertNotEqual(first, second)
        self.assertEqual(second, run())
        self.assertEqual(first.read_bytes(), original)
        self.assertEqual(len(list(first.parent.iterdir())), 2)

    def test_links(self):
        self.path.hardlink_to(self.inbox)
        with self.assertRaises(ValueError):
            self.report()
        self.path.unlink()
        data = self.report()
        folder = self.root / 'local'
        folder.mkdir()
        (folder / 'review-day-2024-02-29.md').hardlink_to(self.inbox)
        with self.assertRaises(ValueError):
            periods.save(self.root, data)

    def diary(self):
        directory = self.root / 'local' / '知识库' / '01-每日笔记'
        directory.mkdir(parents=True)
        return directory

    def vault_report(self, period='day'):
        return periods.summarize(self.root, period, today=ledger.TODAY, vault=True)

    def test_vault_excludes_templates_comment_code_quotes(self):
        ledger.save(self.record)
        diary = self.diary()
        note = diary / '2024-02-29.md'
        self.assertTrue(self.vault_report()['ledger_complete'])
        self.assertFalse(self.vault_report()['journal_complete'])
        content = """---
- [x] yaml
---
# 2024-02-29
[[00-首页|返回首页]]

## 今天想完成什么

- [ ] 写下最重要的一件事

## 实际发生了什么
<!--
- [x] comment
-->
%%
- [ ] comment
%%
> - [ ] quote
```markdown
- [x] code
```
~~~
- [ ] code
~~~
    - [x] indented
`- [ ] inline`
- [ ]
"""
        note.write_text(content, encoding='utf8')
        report = self.vault_report()
        self.assertFalse(report['complete'])
        self.assertEqual(report['journal']['gaps']['empty'], ['2024-02-29'])
        note.write_text(content + '实际做了记录\n', encoding='utf8')
        self.assertTrue(self.vault_report()['complete'])
        self.path.unlink()
        self.assertTrue(self.vault_report()['journal_complete'])
        self.assertFalse(self.vault_report()['ledger_complete'])
        self.assertFalse((diary.parent / '08-个人成长').exists())

    def test_vault_counts_privacy_and_scope(self):
        diary = self.diary()
        for day, text in [
            (27, '- [ ] private task\n- [ ] private  task\n- [ ] secret@example.net'),
            (28, '- [ ] private task\n- [ ] secret@example.net\n- [x] private2'),
            (29, '- [X] private task\n- [ ] private3\n![[outside]]')]:
            (diary / f'2024-02-{day}.md').write_text(text, encoding='utf8')
        (diary / '2024-03-01.md').write_bytes(b'\xff')
        (diary / 'outside.md').hardlink_to(diary / '2024-03-01.md')
        data = self.vault_report('month')
        report = data['journal']
        self.assertEqual(report['recorded'], 3)
        self.assertEqual(report['completed'], 2)
        self.assertEqual(report['unfinished'], 2)
        self.assertEqual(report['repeated'], 2)
        self.assertEqual(report['resolved'], 1)
        self.assertIn('[[01-每日笔记/2024-02-29|2024-02-29]]', periods.render(data))
        for word in ('private', 'secret@example.net', 'outside', '2024-03-01'):
            self.assertNotIn(word, periods.render(data) + json.dumps(data))

    def test_since_cannot_extend_coverage_or_read_earlier_journals(self):
        diary = self.diary()
        (diary / "2024-02-22.md").write_bytes(b"\xff")
        (self.root / "proposed/2024-02-24.md").write_bytes(b"\xff")
        result = periods.summarize(self.root, "month", today=ledger.TODAY, vault=True,
                                   since="2024-02-28")
        self.assertEqual(len(result["gaps"]["before_start"]), 27)
        self.assertEqual(result["journal"]["gaps"]["missing"], ["2024-02-28", "2024-02-29"])
        self.assertFalse(result["complete"])
        with self.assertRaises(ValueError):
            periods.summarize(self.root, "month", end="2024-01-31", today=ledger.TODAY,
                              since="2020-01-01")

    def test_vault_missing_and_links(self):
        with self.assertRaises(ValueError):
            self.vault_report()
        self.assertFalse((self.root / 'local').exists())
        diary = self.diary()
        data = self.vault_report()
        other = self.root / 'unrelated.md'
        other.write_bytes(b'private')
        (diary / '2024-02-29.md').hardlink_to(other)
        with self.assertRaises(ValueError):
            self.vault_report()
        output = diary.parent / '08-个人成长'
        output.mkdir()
        (output / '日复盘-2024-02-29.md').hardlink_to(self.inbox)
        with self.assertRaises(ValueError):
            periods.save(self.root, data)

    def test_vault_save_cli(self):
        diary = self.diary()
        note = diary / '2024-02-29.md'
        note.write_text('- [x] private', encoding='utf8')
        script = self.root / 'review' / 'periods.py'
        script.parent.mkdir()
        shutil.copyfile(SOURCE / script.name, script)
        cmd = [sys.executable, '-I', '-B', '-X', 'utf8', str(script), '--period', 'day', '--end',
               self.record['day'], '--vault', '--apply', '--json']
        data = json.loads(subprocess.check_output(cmd, cwd=self.root))
        self.assertEqual(data['draft'], 'local/知识库/08-个人成长/日复盘-2024-02-29.md')
        saved = self.root / data['draft']
        self.assertEqual(periods.save(self.root, self.vault_report()), data['draft'])
        original = saved.read_bytes()
        self.assertNotIn(b'private', original)
        note.write_text('- [ ] private', encoding='utf8')
        second = periods.save(self.root, self.vault_report())
        self.assertNotEqual(data['draft'], second)
        self.assertEqual(saved.read_bytes(), original)
        self.assertEqual(periods.save(self.root, self.vault_report()), second)


if __name__ == '__main__':
    unittest.main()
