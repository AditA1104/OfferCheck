"""Offline operator setup contract. No GUI or external connections."""
import secrets
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock,patch

import init_pilot as setup


class Setup(unittest.TestCase):
    def setUp(self):
        self.values=("dpg-fixture.singapore-postgres.render.com","fixture_owner",
                     secrets.token_hex(20),secrets.token_hex(24),secrets.token_hex(32))

    def test_inputs_and_endpoint(self):
        host,owner,password,runtime,signing=self.values
        setup.validate_fields(*self.values,False)
        for value in ("localhost",host+".invalid",host+"?sslmode=disable","postgres://"+host):
            with self.assertRaises(setup.Halt):
                setup.validate_fields(value,owner,password,runtime,signing,False)
        with self.assertRaises(setup.Halt):
            setup.validate_fields(host,owner,password,signing,signing,False)
        def validate(**kwargs):
            self.assertEqual(kwargs["dbname"],"offercheck_2uq9")
            self.assertEqual(kwargs["sslmode"],"verify-full")
            self.assertEqual(kwargs["gssencmode"],"disable")
            self.assertEqual(kwargs["port"],5432)
        setup.connect(SimpleNamespace(connect=validate),host,owner,password)

    def test_migrations_only_target_pilot(self):
        for name in ("pilot.sql","pilot-role.sql"):
            body=setup.migration(name)
            for keyword in ("BEGIN;","COMMIT;","DROP ","DELETE FROM","TRUNCATE "):
                self.assertNotIn(keyword,body)
        self.assertEqual(setup.migration("pilot-role.sql").count('ON DATABASE "offercheck_2uq9"'),2)

    def test_refuse_existing_and_expired(self):
        db=MagicMock()
        for i in range(4):
            flags=[True]*4
            flags[i]=False
            db.execute.return_value.fetchone.return_value=flags
            with self.assertRaises(setup.Halt):
                setup.initialize(db,None,self.values[3],"fixture")
            self.assertEqual(db.execute.call_count,1)
            db.reset_mock()

    def test_tls_and_target_required(self):
        db=MagicMock()
        db.info.server_version=180007
        db.pgconn.ssl_in_use=False
        with self.assertRaises(setup.Halt):
            setup.check_target(db,setup.ROLE)
        db.execute.assert_not_called()
        db.pgconn.ssl_in_use=True
        db.execute.return_value.fetchone.return_value=("different",setup.ROLE)
        with self.assertRaises(setup.Halt):
            setup.check_target(db,setup.ROLE)

    def test_no_retry_or_error_details(self):
        with patch.object(setup,"connect",side_effect=RuntimeError("private-marker")) as connect:
            with self.assertRaises(setup.Halt) as exc:
                setup.operate(None,self.values)
            self.assertNotIn("private-marker",str(exc.exception))
            self.assertEqual(connect.call_count,1)

    def test_verify_never_opens_owner_connection(self):
        db=MagicMock()
        with patch.object(setup,"connect",return_value=db) as connect, \
             patch.object(setup,"initialize") as create, patch.object(setup,"verify_runtime"):
            self.assertIn("PASS",setup.operate(None,self.values,True))
            self.assertEqual(connect.call_count,1)
            self.assertEqual(connect.call_args.args[2],setup.ROLE)
            create.assert_not_called()
