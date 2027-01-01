"""How the client sends its requests: address, timeout, logging and ids."""

import logging
import unittest
from unittest.mock import MagicMock, patch

import requests

from peerdomclient import PeerdomClient


def _client(status=200, text="{}", **kwargs):
    client = PeerdomClient("api_1234", **kwargs)
    response = requests.Response()
    response.status_code = status
    response._content = text.encode()
    client.session.request = MagicMock(return_value=response)
    return client


class TestAddress(unittest.TestCase):
    def test_refuses_an_address_that_is_not_plain_https(self):
        for url in (
            "http://api.example.com/v1",
            "api.example.com/v1",
            "ftp://a.example",
            "https://",
            "",
            "https://user:secret@api.example.com/v1",
            "https://api.example.com/v1?a=b",
            "https://api.example.com/v1#a",
            "https://api.example.com/v1#",
            "https://api.example.com/v1?",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                PeerdomClient("api_1234", api_url=url)

    def test_allows_http_only_when_asked(self):
        client = PeerdomClient("api_1234", api_url="http://localhost:3000/v1", allow_http=True)
        self.assertEqual(client.BASE_URL, "http://localhost:3000/v1")
        with self.assertRaises(ValueError):
            PeerdomClient("api_1234", api_url="ftp://localhost/v1", allow_http=True)

    def test_ignores_a_trailing_slash(self):
        client = _client(api_url="https://api.example.com/v1/")
        client.get_peers()
        self.assertEqual(
            client.session.request.call_args.args[1], "https://api.example.com/v1/peers"
        )

    def test_does_not_follow_a_redirect(self):
        """requests would send the API key and the data along to the new address."""
        sent = []

        class Redirecting(requests.adapters.BaseAdapter):
            def send(self, request, **kwargs):
                sent.append(request.url)
                response = requests.Response()
                response.status_code = 307
                response.headers["Location"] = "http://other.example/v1/peers"
                response.request, response.url, response.raw = request, request.url, MagicMock()
                return response

            def close(self):
                pass

        client = PeerdomClient("api_1234")
        client.session.mount("https://", Redirecting())
        client.session.mount("http://", Redirecting())
        with self.assertRaises(requests.HTTPError) as raised:
            client.create_peer("Ann")
        self.assertEqual(raised.exception.response.status_code, 307)
        self.assertEqual(sent, ["https://api.peerdom.org/v1/peers"])


class TestTimeout(unittest.TestCase):
    def test_every_request_has_a_timeout(self):
        client = _client()
        client.get_peers()
        self.assertEqual(client.session.request.call_args.kwargs["timeout"], (5, 30))

    def test_the_timeout_can_be_set(self):
        client = _client(timeout=2)
        client.delete_peer("123")
        self.assertEqual(client.session.request.call_args.kwargs["timeout"], 2)


class TestLogging(unittest.TestCase):
    def test_leaves_the_log_level_to_the_application(self):
        logger = logging.getLogger("PeerdomClient")
        before = logger.level
        try:
            logger.setLevel(logging.WARNING)
            PeerdomClient("api_1234")
            self.assertEqual(logger.level, logging.WARNING)
        finally:
            logger.setLevel(before)

    def test_logs_no_personal_data_and_no_key(self):
        client = _client()
        with self.assertLogs("PeerdomClient", logging.DEBUG) as logs:
            client.update_peer("123", first_name="Ann", birthdate="1990-01-01")
        output = "\n".join(logs.output)
        self.assertIn("PUT", output)
        self.assertIn("peers/123", output)
        for secret in ("Ann", "1990-01-01", "api_1234"):
            self.assertNotIn(secret, output)

    def test_an_error_logs_its_status_and_raises_with_the_answer(self):
        client = _client(status=400, text='{"message": "Ann already exists"}')
        with (
            self.assertLogs("PeerdomClient", logging.DEBUG) as logs,
            self.assertRaises(requests.HTTPError) as raised,
        ):
            client.create_peer("Ann")
        self.assertIn("400", "\n".join(logs.output))
        self.assertNotIn("Ann", "\n".join(logs.output))
        self.assertIn("Ann already exists", raised.exception.response.text)


class TestIds(unittest.TestCase):
    def calls(self, client, value):
        """Every method that puts an id in the address."""
        return {
            "get_peer": lambda: client.get_peer(value),
            "update_peer": lambda: client.update_peer(value, first_name="Ann"),
            "delete_peer": lambda: client.delete_peer(value),
            "get_role": lambda: client.get_role(value),
            "update_role": lambda: client.update_role(value, role_name="Role"),
            "delete_role": lambda: client.delete_role(value),
            "assign_role_to_peer": lambda: client.assign_role_to_peer(value, "1"),
            "unassign_role_from_peer, role": lambda: client.unassign_role_from_peer(value, "1"),
            "unassign_role_from_peer, peer": lambda: client.unassign_role_from_peer("1", value),
            "get_circle": lambda: client.get_circle(value),
            "update_circle": lambda: client.update_circle(value, name="Circle"),
            "delete_circle": lambda: client.delete_circle(value),
        }

    def test_an_id_cannot_change_the_address(self):
        client = _client()
        for name, call in self.calls(client, "../roles/1?a=b#c").items():
            with self.subTest(method=name):
                call()
                url = client.session.request.call_args.args[1]
                self.assertIn("/..%2Froles%2F1%3Fa%3Db%23c", url)
                # What goes over the wire, after requests has normalized it.
                sent = requests.Request("GET", url).prepare().url
                self.assertIn("/..%2Froles%2F1%3Fa%3Db%23c", sent)

    def test_refuses_an_id_that_is_no_id(self):
        for value in ("", ".", "..", None):
            client = _client()
            for name, call in self.calls(client, value).items():
                with self.subTest(method=name, value=value), self.assertRaises(ValueError):
                    call()
            client.session.request.assert_not_called()

    def test_takes_numbers(self):
        client = _client()
        client.get_peer(123)
        self.assertTrue(client.session.request.call_args.args[1].endswith("/peers/123"))


class TestRetries(unittest.TestCase):
    @patch("time.sleep")
    def test_raises_when_the_api_keeps_refusing(self, sleep):
        client = _client(status=429, max_retries=3)
        with self.assertRaises(requests.HTTPError) as raised:
            client.get_peers()
        self.assertEqual(raised.exception.response.status_code, 429)
        self.assertEqual(client.session.request.call_count, 3)
        # Waiting after the last attempt would serve nothing.
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2])

    @patch("time.sleep")
    def test_returns_the_answer_of_a_later_attempt(self, sleep):
        client = _client(text="[]")
        busy = requests.Response()
        busy.status_code = 429
        client.session.request.side_effect = [busy, client.session.request.return_value]
        self.assertEqual(client.get_peers(), [])

    def test_needs_at_least_one_attempt(self):
        with self.assertRaises(ValueError):
            PeerdomClient("api_1234", max_retries=0)


class TestUpdates(unittest.TestCase):
    """The API refuses a field that it does not know, and applies every field that it gets."""

    def test_an_update_sends_only_what_was_given(self):
        client = _client()
        for update in (client.update_circle, client.update_role):
            with self.subTest(method=update.__name__):
                update("1", parent_id="2")
                self.assertEqual(client.session.request.call_args.kwargs["json"], {"parentId": "2"})

    def test_an_update_can_set_a_value_to_false(self):
        client = _client()
        client.update_circle("1", external=False)
        self.assertEqual(client.session.request.call_args.kwargs["json"], {"external": False})

    def test_sends_empty_values(self):
        client = _client()
        client.update_role("1", "", goals=[])
        self.assertEqual(client.session.request.call_args.kwargs["json"], {"name": "", "goals": []})
        client.update_peer("1", percentage=0)
        self.assertEqual(client.session.request.call_args.kwargs["json"], {"percentage": 0})

    def test_an_update_takes_its_other_fields_by_name_only(self):
        client = _client()
        for call in (
            lambda: client.update_circle("1", "Name"),
            lambda: client.update_role("1", "Name", "2"),
        ):
            with self.assertRaises(TypeError):
                call()

    def test_a_role_needs_a_circle(self):
        with self.assertRaises(TypeError):
            _client().create_role("Role", "1")

    def test_an_update_has_no_field_that_the_api_refuses(self):
        client = _client()
        for update, field in (
            (client.update_circle, "map_id"),
            (client.update_circle, "electable"),
            (client.update_role, "map_id"),
        ):
            with self.subTest(method=update.__name__, field=field), self.assertRaises(TypeError):
                update("1", **{field: "2"})


class TestRootNode(unittest.TestCase):
    def test_an_external_circle_is_not_the_root(self):
        client = _client(text='[{"id": "1", "external": true}, {"id": "2", "external": false}]')
        self.assertEqual(client.get_root_node("7"), "2")

    def test_looks_in_the_given_map(self):
        client = _client(text='[{"id": "2"}]')
        client.get_root_node("7")
        self.assertEqual(client.session.request.call_args.kwargs["params"]["mapId"], "7")
        client.session.request.assert_called_once()

    def test_an_archived_map_is_not_the_active_map(self):
        archived = '{"id": "1", "draft": false, "archived": true}'
        client = _client(text=f'[{archived}, {{"id": "2", "draft": false, "archived": false}}]')
        self.assertEqual(client.get_active_map(), "2")
        with self.assertRaises(LookupError):
            _client(text=f"[{archived}]").get_active_map()
