"""Strict HTML response checks must run before reading the upstream body."""
from email.message import Message
from unittest.mock import Mock

import pytest
from qaforge import target_transport as transport
from qaforge.target_gateway import PinnedRequest

REQUEST = PinnedRequest("example.com", "1.1.1.1", "/")


@pytest.mark.parametrize("status,values,accepted", [
    (200,["text/html; charset=utf-8"],True), (404,["Text/HTML; Charset=UTF-8"],True),
    (500,["text/html; charset=utf-8"],True), (200,[],False),
    (200,["text/html"],False), (200,["application/json"],False),
    (200,["text/html; charset=latin-1"],False),
    (200,["text/html; charset=utf-8","text/html; charset=utf-8"],False),
    (201,["text/html; charset=utf-8"],False), (403,["text/html; charset=utf-8"],False),
])
def test_static_response_media_type(monkeypatch,status,values,accepted):
    headers=Message()
    headers["Content-Length"]="2"
    for value in values:
        headers["Content-Type"]=value
    response=Mock(status=status,headers=headers)
    response.read.return_value=b"ok"
    connection=Mock()
    connection.getresponse.return_value=response
    monkeypatch.setattr(transport,"_PinnedHTTPSConnection",Mock(return_value=connection))
    if accepted:
        assert transport._read_pinned(REQUEST,require_html=True)==transport.ReadResponse(status,b"ok")
        response.read.assert_called_once_with(2)
    else:
        with pytest.raises(transport.TransportDenied,match="Static HTML response required"):
            transport._read_pinned(REQUEST,require_html=True)
        response.read.assert_not_called()
    connection.close.assert_called_once()
