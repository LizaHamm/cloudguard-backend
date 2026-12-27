"""Opt-in ticket creation for a controlled pedagogical pilot."""
import os


def ticket_options():
    if os.getenv("ML_TICKET_PILOT") == "true":
        return {"create_tickets": True, "pilot_tickets": True}
    return {"create_tickets": False}


def ticket_creation_allowed(
    *, create_tickets, production_enabled, pilot_tickets,
    synthetic, inserted, technician_id, linked_incidents,
):
    if not create_tickets or synthetic or not inserted:
        return False

    if pilot_tickets:
        # Distinct from production approval: require an assigned technician
        # and permit at most one incident link per batch.
        return technician_id is not None and linked_incidents == 0

    return production_enabled
