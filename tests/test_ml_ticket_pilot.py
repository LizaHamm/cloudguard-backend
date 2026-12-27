import os
import unittest
from unittest.mock import patch

from app.ml.ticket_pilot import ticket_creation_allowed, ticket_options


class TicketPilotTests(unittest.TestCase):
    def test_explicit_opt_in(self):
        for value in ("", "false", "True", "1"):
            with patch.dict(os.environ, {"ML_TICKET_PILOT": value}):
                self.assertEqual(ticket_options(), {"create_tickets": False})
        with patch.dict(os.environ, {"ML_TICKET_PILOT": "true"}):
            self.assertEqual(
                ticket_options(),
                {"create_tickets": True, "pilot_tickets": True},
            )

    def test_pilot_guards(self):
        params = dict(
            create_tickets=True, production_enabled=False,
            pilot_tickets=True, synthetic=False, inserted=True,
            technician_id=2, linked_incidents=0,
        )
        self.assertTrue(ticket_creation_allowed(**params))
        for override in (
            {"create_tickets": False}, {"synthetic": True},
            {"inserted": False}, {"technician_id": None},
            {"linked_incidents": 1}, {"linked_incidents": 2},
            {"pilot_tickets": False},
            {"production_enabled": True, "linked_incidents": 1},
        ):
            with self.subTest(override=override):
                self.assertFalse(ticket_creation_allowed(**(params | override)))

    def test_original_production_guard_preserved(self):
        params = dict(
            create_tickets=True, production_enabled=True,
            pilot_tickets=False, synthetic=False, inserted=True,
            technician_id=None, linked_incidents=2,
        )
        self.assertTrue(ticket_creation_allowed(**params))
        self.assertFalse(ticket_creation_allowed(
            **(params | {"production_enabled": False})
        ))
        self.assertFalse(ticket_creation_allowed(
            **(params | {"synthetic": True})
        ))


if __name__ == "__main__":
    unittest.main()
