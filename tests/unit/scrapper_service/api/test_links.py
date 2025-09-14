from unittest.mock import AsyncMock, patch

from fastapi import status

from common.models.link_schema import LinkSchema
from scrapper_service.models.models import Link
from scrapper_service.repositories import ChatLinkRepository


TG_CHAT_ID = 12345
TEST_URL = "http://example.com"


def test_list_links_success(client, mock_chat_link_repo):
    with patch("scrapper_service.api.links.get_chat_link_repository", return_value=mock_chat_link_repo):
        links_data = [
            LinkSchema(url="http://a.com", tags=["t1"], filters=[]),
            LinkSchema(url="http://b.com", tags=[], filters=["f1"]),
        ]
        mock_chat_link_repo.list.return_value = links_data

        resp = client.get("/links", headers={"Tg-Chat-Id": str(TG_CHAT_ID)})
        assert resp.status_code == status.HTTP_200_OK

        body = resp.json()
        assert body["size"] == 2
        assert body["links"][0]["url"] == "http://a.com"
        assert body["links"][1]["url"] == "http://b.com"
        mock_chat_link_repo.list.assert_awaited_once_with(TG_CHAT_ID)


def test_list_links_empty(client, mock_chat_link_repo):
    with patch("scrapper_service.api.links.get_chat_link_repository", return_value=mock_chat_link_repo):
        mock_chat_link_repo.list.return_value = []

        resp = client.get("/links", headers={"Tg-Chat-Id": str(TG_CHAT_ID)})
        assert resp.status_code == status.HTTP_200_OK

        body = resp.json()
        assert body["size"] == 0
        assert body["links"] == []
        mock_chat_link_repo.list.assert_awaited_once_with(TG_CHAT_ID)


def test_add_link_success(client, mock_link_repo, mock_chat_repo):
    with patch("scrapper_service.api.links.get_chat_repository", return_value=mock_chat_repo), patch("scrapper_service.api.links.get_link_repository", return_value=mock_link_repo):
        mock_chat_repo.has_chat.return_value = True
        mock_link_repo.add.return_value = LinkSchema(url=TEST_URL, tags=["new"], filters=[])

        payload = {"link": TEST_URL, "tags": ["new"], "filters": []}
        resp = client.post("/links", json=payload, headers={"Tg-Chat-Id": str(TG_CHAT_ID)})
        assert resp.status_code == status.HTTP_200_OK

        body = resp.json()
        assert body["url"] == TEST_URL
        assert body["tags"] == ["new"]
        mock_chat_repo.has_chat.assert_awaited_once_with(TG_CHAT_ID)
        args = mock_link_repo.add.call_args[0]
        assert args[0] == TG_CHAT_ID
        assert isinstance(args[1], LinkSchema)


def test_add_link_chat_not_registered(client, mock_link_repo, mock_chat_repo):
    with patch("scrapper_service.api.links.get_chat_repository", return_value=mock_chat_repo), patch("scrapper_service.api.links.get_link_repository", return_value=mock_link_repo):
        mock_chat_repo.has_chat.return_value = False

        payload = {"link": TEST_URL, "tags": [], "filters": []}
        resp = client.post("/links", json=payload, headers={"Tg-Chat-Id": str(TG_CHAT_ID)})
        assert resp.status_code == status.HTTP_404_NOT_FOUND

        body = resp.json()
        assert "Чат не зарегистрирован" in body["detail"]["description"]
        mock_chat_repo.has_chat.assert_awaited_once_with(TG_CHAT_ID)


def test_add_link_already_exists(client, mock_link_repo, mock_chat_repo):
    with patch("scrapper_service.api.links.get_chat_repository", return_value=mock_chat_repo), patch(
            "scrapper_service.api.links.get_link_repository", return_value=mock_link_repo):
        mock_link = AsyncMock(spec=Link)
        mock_link.url = TEST_URL
        mock_chat_repo.has_chat.return_value = True
        mock_link_repo.add.return_value = mock_link

        payload = {"link": TEST_URL, "tags": [], "filters": []}
        resp = client.post("/links", json=payload, headers={"Tg-Chat-Id": str(TG_CHAT_ID)})
        body = resp.json()
        assert resp.status_code == status.HTTP_200_OK
        assert body["url"] == TEST_URL


def test_remove_link_success(client, mock_link_repo, mock_chat_repo):
    with patch("scrapper_service.api.links.get_chat_repository", return_value=mock_chat_repo), patch(
            "scrapper_service.api.links.get_link_repository", return_value=mock_link_repo):
        removed = LinkSchema(url=TEST_URL, tags=[], filters=[])
        mock_link_repo.remove.return_value = (True, removed)

        payload = {"link": TEST_URL}
        resp = client.request("DELETE", "/links", json=payload, headers={"Tg-Chat-Id": str(TG_CHAT_ID)})
        assert resp.status_code == status.HTTP_200_OK

        body = resp.json()
        assert body["url"] == TEST_URL
        mock_link_repo.remove.assert_awaited_once_with(TG_CHAT_ID, TEST_URL)
