"""Add-on-owned Manager metadata stays bounded and plain text."""
import sys
import unittest
import threading
from pathlib import Path
from unittest.mock import patch, PropertyMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import manager


class ManagerUI(unittest.TestCase):
    def test_supervisor_reads_are_bounded_but_actions_keep_long_timeout(self):
        with patch.object(manager.provisioner, 'supervisor', return_value={}) as supervisor:
            manager.sup_slow('GET', '/addons')
            self.assertEqual(supervisor.call_args.kwargs['timeout'], manager.READ_TIMEOUT)
            manager.sup_slow('POST', '/addons/example/install')
            self.assertEqual(supervisor.call_args.kwargs['timeout'], manager.SLOW)

    def test_installed_addon_details_are_loaded_concurrently_without_reordering(self):
        catalogue = [{'slug': 'ih_a', 'name': 'A'}, {'slug': 'ih_b', 'name': 'B'}]
        instance = manager.Manager([], usage_path='/nonexistent/usage.json')
        installed = {name: {'state': 'started', 'version': '1', 'latest': '1', 'update': False}
                     for name in ('ih_a', 'ih_b')}
        barrier = threading.Barrier(2, timeout=2)
        def live(full, row):
            barrier.wait()
            row['boot'] = 'auto'
        with patch.object(manager.Manager, 'catalogue', new_callable=PropertyMock, return_value=catalogue), \
             patch.object(instance, 'context', return_value=('test', 'repo')), \
             patch.object(instance, 'installed_map', return_value=installed), \
             patch.object(instance, '_live', side_effect=live):
            rows = instance._rows()
        self.assertEqual([r['slug'] for r in rows], ['ih_a', 'ih_b'])
        self.assertTrue(all(r['boot'] == 'auto' for r in rows))

    def test_jobs_timeout_is_not_reported_as_not_installed(self):
        instance = manager.Manager([], usage_path='/nonexistent/usage.json')
        with patch.object(instance, '_jobs_full', return_value='example_jobs'), \
             patch.object(instance, 'sup', side_effect=manager.provisioner.SupError('TimeoutError')):
            code, result = instance.plugins()
        self.assertEqual(code, 502)
        self.assertIn('error', result)

    def test_contribution_filters_unrelated_fields(self):
        catalogue = [{"slug": "ih_jobs_backup", "name": "Backup", "requires": [],
                      "ui": {"title": "Backup jobs", "purpose": "Reports backup status",
                             "secret": "do not return", "description": "not part of the contract"}}]

        def supervisor(method, path, body=None):
            if path == "/addons/self/info":
                return {"slug": "abc123_ih_orchestrator", "repository": "repo"}
            if path == "/addons":
                return {"addons": []}
            raise AssertionError(path)

        instance = manager.Manager(catalogue, sup=supervisor, usage_path="/nonexistent/usage.json")
        rows = instance._rows()
        self.assertEqual(rows[0]["ui"], {"title": "Backup jobs", "purpose": "Reports backup status"})


if __name__ == "__main__":
    unittest.main()
