"""How the client sends its requests: address, timeout, logging and ids."""

import logging
import unittest
from unittest.mock import MagicMock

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
    def test_refuses_an_address_without_https(self):
        for url in ("http://api.example.com/v1", "api.example.com/v1", "ftp://a.example", "https://", ""):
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
        self.assertEqual(client.session.request.call_args.args[1], "https://api.example.com/v1/peers")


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
        with self.assertLogs("PeerdomClient", logging.DEBUG) as logs:
            with self.assertRaises(requests.HTTPError) as raised:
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
