# -*- coding: utf-8 -*-
"""
Paragon Transit
Creator: Aryez
Year: 2026
Part of: Paragon TV Project

The add-on session: the list of boxes and the numbered slots on each.

Small on purpose. Paragon Home's equivalent carries a device cache, a hub, a
scene list and a schedule; this add-on has one piece of saved state, so this
is little more than a lazily-loaded list with the writes funnelled through one
place.
"""

import places as places_lib
import addon_utils as utils


class ParagonTransit(object):
    """Everything the add-on needs, which is the box list."""

    def __init__(self):
        # Before anything is read: the speed dial was a menu inside Paragon
        # Home first, and the boxes set up there are worth keeping.
        utils.adopt_from_paragon_home()
        self._places = None

    # -- the box list ------------------------------------------------------

    @property
    def places(self):
        """Hosts and their numbered directory slots, seeded on first read."""
        if self._places is None:
            raw = utils.read_json(places_lib.PLACES_FILE, default=None)
            if raw is None:
                self._places = places_lib.default_places()
                self.save_places()
            else:
                self._places = places_lib.normalise_all(raw)
        return self._places

    def save_places(self):
        return utils.write_json(places_lib.PLACES_FILE, self._places or [])

    def host_by_id(self, host_id):
        return places_lib.find_host(self.places, host_id)

    def local_host(self):
        return places_lib.find_host(self.places, places_lib.LOCAL_ID)

    def save_host(self, host):
        """Add or update one host, keeping the picker's order. True if saved."""
        cleaned = places_lib.normalise_host(host)
        if cleaned is None:
            return False
        existing = places_lib.find_host(self.places, cleaned['id'])
        if existing is not None:
            self._places[self._places.index(existing)] = cleaned
        else:
            self._places.append(cleaned)
        return self.save_places()

    def remove_host(self, host_id):
        """Forget a box. The local one cannot be removed -- it is this box."""
        if (host_id or '').strip().lower() == places_lib.LOCAL_ID:
            return False
        existing = places_lib.find_host(self.places, host_id)
        if existing is None:
            return False
        self._places.remove(existing)
        return self.save_places()
