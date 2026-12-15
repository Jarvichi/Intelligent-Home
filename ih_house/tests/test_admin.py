"""Family (non-admin) access: who counts as admin, what they get, and that they cannot write."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ui_server as U

USERS = [{'id': 'own', 'is_owner': True, 'group_ids': ['system-admin'], 'is_active': True},
         {'id': 'adm', 'is_owner': False, 'group_ids': ['system-admin'], 'is_active': True},
         {'id': 'off', 'is_owner': False, 'group_ids': ['system-admin'], 'is_active': False},
         {'id': 'fam', 'is_owner': False, 'group_ids': ['system-users'], 'is_active': True}]


class FakeHA:
    def __init__(self, users=USERS, fail=False):
        self.users, self.fail, self.calls = users, fail, 0

    def ws(self, m):
        self.calls += 1
        if self.fail:
            raise RuntimeError('down')
        assert m == {'type': 'config/auth/list'}
        return self.users


def fresh():
    U._admins.update(t=0.0, ids=frozenset())


class Admin(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_ids(self):
        self.assertEqual(U.admin_ids_from(USERS), frozenset({'own', 'adm'}))

    def test_who_is_admin(self):
        ha = FakeHA()
        h = lambda u: {U.USER_HEADER: u} if u is not None else {}
        self.assertTrue(U.is_admin(h('own'), ha, now=1000))
        self.assertTrue(U.is_admin(h('adm'), ha, now=1001))
        self.assertFalse(U.is_admin(h('fam'), ha, now=1001))
        self.assertFalse(U.is_admin(h('off'), ha, now=1001))
        self.assertFalse(U.is_admin(h('nobody'), ha, now=1001))
        self.assertFalse(U.is_admin(h(None), ha, now=1001))
        self.assertEqual(ha.calls, 1)   # cached

    def test_lookup_failure_is_not_admin(self):
        self.assertFalse(U.is_admin({U.USER_HEADER: 'adm'}, FakeHA(fail=True), now=1000))

    def test_failed_refresh_keeps_last_answer(self):
        self.assertTrue(U.is_admin({U.USER_HEADER: 'adm'}, FakeHA(), now=1000))
        self.assertTrue(U.is_admin({U.USER_HEADER: 'adm'}, FakeHA(fail=True), now=1000 + U.ADMIN_TTL + 1))
        self.assertFalse(U.is_admin({U.USER_HEADER: 'fam'}, FakeHA(fail=True), now=1000 + U.ADMIN_TTL + 2))

    def test_payload(self):
        full = {'ha_ok': True, 'tabs': [{'slug': 'status'}, {'slug': 'networks'}], 'data': {'status': {}, 'networks': {'x': 1}}}
        fam = U.payload_for(full, False)
        self.assertEqual([t['slug'] for t in fam['tabs']], ['status'])
        self.assertNotIn('networks', fam['data'])
        self.assertEqual(fam['me'], {'admin': False})
        adm = U.payload_for(full, True)
        self.assertEqual(len(adm['tabs']), 2)
        self.assertEqual(adm['me'], {'admin': True})
        self.assertEqual(len(full['tabs']), 2)   # the shared cache is not changed


if __name__ == '__main__':
    unittest.main()
