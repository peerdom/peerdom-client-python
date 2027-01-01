# Peerdom API client

import logging
import time
from urllib.parse import quote, urlsplit

import requests

API_URL = "https://api.peerdom.org/v1"

# Seconds to wait for a connection, and for the API to answer.
DEFAULT_TIMEOUT = (5, 30)


class PeerdomClient:
    """
    Client for interacting with the Peerdom API.

    Every method returns the API's answer, and raises requests.HTTPError when the API
    refuses the request. An optional parameter that is left out, or None, is not sent.

    Parameters:
        api_key (str): API key for authentication.
        max_retries (int, optional): How often a request is sent at most, while the API
            answers that there are too many requests (429).
        api_url (str, optional): Address of the API. Must start with https://, because
            the API key is sent with every request.
        timeout (float or tuple, optional): Seconds to wait for the API, as one number or
            as (connect, read).
        allow_http (bool, optional): Accept an http:// address too. Only for local testing:
            the API key and all data are then sent unencrypted.

    Raises:
        ValueError: If api_url is not a plain https:// address, or max_retries is below 1.
    """

    def __init__(
        self,
        api_key: str,
        max_retries: int = 3,
        api_url: str = API_URL,
        timeout: float | tuple[float, float] = DEFAULT_TIMEOUT,
        allow_http: bool = False,
    ):
        if max_retries < 1:
            raise ValueError("max_retries must be at least 1")
        self.api_key = api_key
        self.max_retries = max_retries
        self.timeout = timeout
        self.BASE_URL = _checked_api_url(api_url, allow_http)

        self.session = requests.Session()
        self.session.headers["X-Api-Key"] = api_key

        # The level is the application's to choose.
        self.logger = logging.getLogger("PeerdomClient")

    def _make_request(self, method: str, endpoint: str, **kwargs):
        """
        Send a request and return the API's answer. Waits and tries again on a 429.
        """
        url = f"{self.BASE_URL}/{endpoint}"
        for attempt in range(self.max_retries):
            if attempt:
                self.logger.warning("Rate limit exceeded. Retrying...")
                time.sleep(2 ** (attempt - 1))
            # No request or response bodies in the log: they hold personal data.
            self.logger.debug("Request: %s %s", method, url)
            # A redirect could send the API key and the data to another address.
            response = self.session.request(
                method, url, timeout=self.timeout, allow_redirects=False, **kwargs
            )
            if response.status_code != 429:
                break

        if response.status_code >= 300:
            self.logger.error("Error %s: %s %s", response.status_code, method, url)
            # The exception carries the response, for an application that needs its text.
            message = f"{response.status_code} {response.reason}: {method} {url}"
            raise requests.HTTPError(message, response=response)
        return response.json()

    def _get(self, endpoint: str, with_customfields: bool = False, **params):
        """
        Send a GET request. requests leaves out a parameter that is None.
        """
        params["with"] = "customfields" if with_customfields else None
        return self._make_request("GET", endpoint, params=params)

    # PEERS

    def get_peers(
        self,
        limit: int | None = None,
        offset: int | None = None,
        with_customfields: bool = False,
    ) -> list:
        """
        Get all current peers.

        Parameters:
            limit (int, optional): Maximum number of peers to return.
            offset (int, optional): Number of peers to skip.
            with_customfields (bool, optional): Whether to include custom fields.
        """
        return self._get("peers", with_customfields, limit=limit, offset=offset)

    def get_peer(self, peer_id: str, with_customfields: bool = False) -> dict:
        """
        Get one peer.

        Parameters:
            peer_id (str): The id of the peer.
            with_customfields (bool, optional): Whether to include custom fields.
        """
        return self._get(f"peers/{_path_id(peer_id)}", with_customfields)

    def create_peer(
        self,
        first_name: str,
        last_name: str | None = None,
        nick_name: str | None = None,
        percentage: float | None = None,
    ) -> dict:
        """
        Create a peer.

        Parameters:
            first_name (str): First name of the peer.
            last_name (str, optional): Last name of the peer.
            nick_name (str, optional): Nickname of the peer.
            percentage (float, optional): Employment percentage of the peer, 0 to 100.
        """
        data = _given(
            firstName=first_name,
            lastName=last_name,
            nickName=nick_name,
            percentage=percentage,
        )
        return self._make_request("POST", "peers", json=data)

    def update_peer(
        self,
        peer_id: str,
        first_name: str | None = None,
        last_name: str | None = None,
        nick_name: str | None = None,
        birthdate: str | None = None,
        percentage: float | None = None,
    ) -> dict:
        """
        Update a peer.

        Parameters:
            peer_id (str): The id of the peer.
            first_name (str, optional): The new first name.
            last_name (str, optional): The new last name.
            nick_name (str, optional): The new nickname.
            birthdate (str, optional): The new birthdate, as YYYY-MM-DD.
            percentage (float, optional): The new employment percentage, 0 to 100.
        """
        data = _given(
            firstName=first_name,
            lastName=last_name,
            nickName=nick_name,
            birthdate=birthdate,
            percentage=percentage,
        )
        return self._make_request("PUT", f"peers/{_path_id(peer_id)}", json=data)

    def delete_peer(self, peer_id: str) -> dict:
        """
        Let a peer go: they lose their access and roles, and become a former peer.
        """
        return self._make_request("DELETE", f"peers/{_path_id(peer_id)}")

    # ROLES

    def get_roles(
        self,
        limit: int | None = None,
        offset: int | None = None,
        with_customfields: bool = False,
    ) -> list:
        """
        Get all roles of the active map.

        Parameters:
            limit (int, optional): Maximum number of roles to return.
            offset (int, optional): Number of roles to skip.
            with_customfields (bool, optional): Whether to include custom fields.
        """
        return self._get("roles", with_customfields, limit=limit, offset=offset)

    def get_role(self, role_id: str, with_customfields: bool = False) -> dict:
        """
        Get one role.

        Parameters:
            role_id (str): The id of the role.
            with_customfields (bool, optional): Whether to include custom fields.
        """
        return self._get(f"roles/{_path_id(role_id)}", with_customfields)

    def create_role(
        self,
        role_name: str,
        map_id: str,
        parent_id: str,
        electable: bool | None = None,
        external: bool | None = None,
        custom_fields: dict | None = None,
        goals: list[dict] | None = None,
    ) -> dict:
        """
        Create a role.

        Parameters:
            role_name (str): The name of the role.
            map_id (str): The id of the map to which the role belongs.
            parent_id (str): The id of the circle that the role is in.
            electable (bool, optional): Whether the role is electable.
            external (bool, optional): Whether the role is outside the organization.
            custom_fields (dict, optional): Custom fields of the role.
            goals (list, optional): Goals of the role, such as
                [{"data": {"name": "Goal", "order": 0, "isComplete": False}}].
        """
        data = _given(
            name=role_name,
            mapId=map_id,
            parentId=parent_id,
            electable=electable,
            external=external,
            customFields=custom_fields,
            goals=goals,
        )
        return self._make_request("POST", "roles", json=data)

    def update_role(
        self,
        role_id: str,
        role_name: str | None = None,
        *,
        parent_id: str | None = None,
        electable: bool | None = None,
        external: bool | None = None,
        custom_fields: dict | None = None,
        goals: list[dict] | None = None,
    ) -> dict:
        """
        Update a role.

        Parameters:
            role_id (str): The id of the role.
            role_name (str, optional): The new name.
            parent_id (str, optional): The id of the circle to move the role to.
            electable (bool, optional): Whether the role is electable.
            external (bool, optional): Whether the role is outside the organization. True
                takes it out of its circle. False puts it under the root circle, even when
                parent_id names another one.
            custom_fields (dict, optional): Custom fields to change.
            goals (list, optional): The new goals, in the form that create_role describes. They
                replace the current ones.
        """
        data = _given(
            name=role_name,
            parentId=parent_id,
            electable=electable,
            external=external,
            customFields=custom_fields,
            goals=goals,
        )
        return self._make_request("PUT", f"roles/{_path_id(role_id)}", json=data)

    def delete_role(self, role_id: str) -> dict:
        """
        Delete a role.
        """
        return self._make_request("DELETE", f"roles/{_path_id(role_id)}")

    # ASSIGN

    def assign_role_to_peer(
        self,
        role_id: str,
        peer_id: str,
        percentage: float | None = None,
        focus: str | None = None,
        elected_until: str | None = None,
    ) -> dict:
        """
        Assign a role to a peer.

        Parameters:
            role_id (str): The id of the role.
            peer_id (str): The id of the peer.
            percentage (float, optional): The peer's percentage in the role, 0 to 100.
            focus (str, optional): The peer's focus in the role.
            elected_until (str, optional): The date until which the peer is elected.
        """
        if percentage is not None and not 0 <= percentage <= 100:
            raise ValueError("Percentage must be between 0 and 100")
        data = _given(
            peerId=peer_id,
            percentage=percentage,
            focus=focus,
            electedUntil=elected_until,
        )
        return self._make_request("POST", f"roles/{_path_id(role_id)}/peers", json=data)

    def unassign_role_from_peer(self, role_id: str, peer_id: str) -> dict:
        """
        Take a role away from a peer.
        """
        return self._make_request("DELETE", f"roles/{_path_id(role_id)}/peers/{_path_id(peer_id)}")

    # CIRCLES (the API calls them groups)

    def get_circles(
        self,
        limit: int | None = None,
        offset: int | None = None,
        with_customfields: bool = False,
        map_id: str | None = None,
    ) -> list:
        """
        Get all circles of a map.

        Parameters:
            limit (int, optional): Maximum number of circles to return.
            offset (int, optional): Number of circles to skip.
            with_customfields (bool, optional): Whether to include custom fields.
            map_id (str, optional): The id of the map. Defaults to the active map.
        """
        return self._get("groups", with_customfields, limit=limit, offset=offset, mapId=map_id)

    def get_circle(self, circle_id: str, with_customfields: bool = False) -> dict:
        """
        Get one circle.

        Parameters:
            circle_id (str): The id of the circle.
            with_customfields (bool, optional): Whether to include custom fields.
        """
        return self._get(f"groups/{_path_id(circle_id)}", with_customfields)

    def create_circle(
        self,
        map_id: str,
        name: str,
        parent_id: str | None = None,
        electable: bool | None = None,
        external: bool | None = None,
        custom_fields: dict | None = None,
    ) -> dict:
        """
        Create a circle.

        Parameters:
            map_id (str): The id of the map to which the circle belongs.
            name (str): The name of the circle.
            parent_id (str, optional): The id of the circle that the new one is in. The API
                requires it, unless the circle is external.
            electable (bool, optional): Whether the circle is electable.
            external (bool, optional): Whether the circle is outside the organization.
            custom_fields (dict, optional): Custom fields of the circle.
        """
        data = _given(
            name=name,
            mapId=map_id,
            parentId=parent_id,
            electable=electable,
            external=external,
            customFields=custom_fields,
        )
        return self._make_request("POST", "groups", json=data)

    def update_circle(
        self,
        circle_id: str,
        *,
        name: str | None = None,
        parent_id: str | None = None,
        external: bool | None = None,
        custom_fields: dict | None = None,
    ) -> dict:
        """
        Update a circle.

        Parameters:
            circle_id (str): The id of the circle.
            name (str, optional): The new name.
            parent_id (str, optional): The id of the circle to move this one to.
            external (bool, optional): Whether the circle is outside the organization. True
                takes it out of its circle. False puts it under the root circle, even when
                parent_id names another one.
            custom_fields (dict, optional): Custom fields to change.
        """
        data = _given(
            name=name,
            parentId=parent_id,
            external=external,
            customFields=custom_fields,
        )
        return self._make_request("PUT", f"groups/{_path_id(circle_id)}", json=data)

    def delete_circle(self, circle_id: str) -> dict:
        """
        Delete a circle, with every circle and role in it.
        """
        return self._make_request("DELETE", f"groups/{_path_id(circle_id)}")

    # MAPS

    def get_maps(
        self,
        limit: int | None = None,
        offset: int | None = None,
        with_customfields: bool = False,
    ) -> list:
        """
        Get all maps, with drafts and archived ones. The API ignores the parameters for now.
        """
        return self._get("maps", with_customfields, limit=limit, offset=offset)

    def get_active_map(self) -> str:
        """
        Get the id of the active map.

        Raises:
            LookupError: If there is no active map.
        """
        for item in self.get_maps():
            if not item["draft"] and not item.get("archived"):
                return item["id"]
        raise LookupError("No active map found")

    def get_root_node(self, mapId: str | None = None) -> str:
        """
        Get the id of the root circle of a map.

        Parameters:
            mapId (str, optional): The id of the map. Defaults to the active map.

        Raises:
            LookupError: If the map has no root circle.
        """
        for circle in self.get_circles(map_id=mapId):
            # An external circle has no parent either.
            if not circle.get("parentId") and not circle.get("external"):
                return circle["id"]
        raise LookupError("No root circle found")


def _checked_api_url(api_url: str, allow_http: bool) -> str:
    """
    The API address without a trailing slash, or a ValueError if it is not plain https.
    """
    parts = urlsplit(api_url)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("api_url must be an address starting with https://")
    if any(character in api_url for character in "@?#"):
        raise ValueError("api_url must not contain @, ? or #")
    if parts.scheme == "http" and not allow_http:
        raise ValueError("api_url must start with https://, or set allow_http=True to test locally")
    return api_url.rstrip("/")


def _path_id(value) -> str:
    """
    An id as one part of an address. Encoded, so that it cannot point to another address.
    """
    text = "" if value is None else str(value)
    if text in ("", ".", ".."):
        raise ValueError("An id is required")
    return quote(text, safe="")


def _given(**fields) -> dict:
    """
    The fields that have a value. False, 0 and "" are values, None is not.
    """
    return {name: value for name, value in fields.items() if value is not None}
