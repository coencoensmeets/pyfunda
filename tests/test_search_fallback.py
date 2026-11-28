import unittest
from unittest.mock import patch

from curl_cffi.requests.exceptions import HTTPError

from funda import Funda, FundaRequestError, Listing
from funda.exceptions import SearchError
from tests.test_client import FakeResponse, FakeTransport


class PacedFakeTransport(FakeTransport):
    def __init__(self, *responses) -> None:
        super().__init__(*responses)
        self.paced: list[str] = []

    def post(self, url: str, *, profile: str = "listing", data=None, json_data=None):
        response = super().post(url, profile=profile, data=data, json_data=json_data)
        if isinstance(response, Exception):
            raise response
        return response

    def _pace_request(self, url: str) -> None:
        self.paced.append(url)


class FakeWebSession:
    def __init__(self, response) -> None:
        self.response = response
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def close(self) -> None:
        pass


AKAMAI_403 = FakeResponse(
    403, text="<HTML><HEAD><TITLE>Access Denied</TITLE></HEAD><BODY>Access Denied</BODY>"
)


class SearchFallbackTests(unittest.TestCase):
    def client(self, mobile_response, web_response) -> tuple[Funda, PacedFakeTransport, FakeWebSession]:
        client = Funda()
        transport = PacedFakeTransport(mobile_response)
        web = FakeWebSession(web_response)
        client._transport = transport
        client._web_session = web
        return client, transport, web

    def test_falls_back_on_mobile_status_codes(self) -> None:
        expected = [Listing(global_id=1)]
        for status in (401, 403):
            with self.subTest(status=status):
                client, transport, web = self.client(
                    FakeResponse(status, text="no token provided"), FakeResponse(200, text="")
                )
                with patch("funda.funda.extract_search_state", return_value={}), patch(
                    "funda.funda.parse_web_search_results", return_value=expected
                ):
                    self.assertEqual(client.search(), expected)
                self.assertEqual(len(web.calls), 1)
                self.assertEqual(transport.paced, [web.calls[0][0]])

    def test_falls_back_when_mobile_transport_fails(self) -> None:
        client, _, web = self.client(
            FundaRequestError("connection reset"), FakeResponse(200, text="")
        )
        with patch("funda.funda.extract_search_state", return_value={}), patch(
            "funda.funda.parse_web_search_results", return_value=[]
        ):
            self.assertEqual(client.search(), [])
        self.assertEqual(len(web.calls), 1)

    def test_does_not_fall_back_on_other_status_codes(self) -> None:
        client, _, web = self.client(FakeResponse(500, text="boom"), FakeResponse(200))
        with self.assertRaises(SearchError) as ctx:
            client.search()
        self.assertEqual(ctx.exception.status_code, 500)
        self.assertEqual(web.calls, [])

    def test_akamai_block_on_both_paths_gives_actionable_error(self) -> None:
        client, _, _ = self.client(FakeResponse(401, text="no token provided"), AKAMAI_403)
        with self.assertRaises(SearchError) as ctx:
            client.search("amsterdam")
        message = str(ctx.exception)
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("Akamai denied the request", message)
        self.assertIn("mobile search API was also unavailable", message)

    def test_web_connection_error_is_wrapped(self) -> None:
        client, _, _ = self.client(
            FakeResponse(401, text="no token provided"),
            HTTPError("curl: (92) HTTP/2 stream 1 reset by server"),
        )
        with self.assertRaises(SearchError) as ctx:
            client.search("amsterdam")
        self.assertIsInstance(ctx.exception.__cause__.__cause__, HTTPError)
        self.assertIsNone(ctx.exception.status_code)


if __name__ == "__main__":
    unittest.main()
