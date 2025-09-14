import asyncio
import datetime as dt
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from common.models.link_schema import LinkSchema


UPDATE_MOCK = MagicMock()
UPDATE_MOCK.created_at = dt.datetime.now(dt.UTC)
UPDATE_MOCK.type = "push"
UPDATE_MOCK.title = "new commit"
UPDATE_MOCK.url = "http://some.url/to/update"
UPDATE_MOCK.user = "some_user"
UPDATE_MOCK.body = "commit message"
UPDATE_MOCK.question_title = "Some SO question"


@pytest.fixture(autouse=True)
def setup_scheduler_mocks(monkeypatch, async_session, repo_mock, gh_client_mock, so_client_mock):
    async_context_manager = AsyncMock()
    async_context_manager.__aenter__.return_value = async_session
    monkeypatch.setattr(
        "scrapper_service.scheduler.get_session_context",
        lambda: async_context_manager,
    )

    monkeypatch.setattr(
        "scrapper_service.scheduler.get_chat_repository",
        lambda session: repo_mock,
    )
    monkeypatch.setattr(
        "scrapper_service.scheduler.get_chat_link_repository",
        lambda session: repo_mock,
    )

    gh_client_mock.get_updates = AsyncMock()
    so_client_mock.get_updates = AsyncMock()


@pytest.mark.asyncio
async def test_tick_no_users(scheduler, repo_mock, bot_client_mock):
    repo_mock.all_users.return_value = []
    await scheduler._tick()
    repo_mock.list.assert_not_called()
    bot_client_mock.send_update.assert_not_called()


@pytest.mark.asyncio
async def test_tick_no_links(scheduler, repo_mock, bot_client_mock):
    repo_mock.all_users.return_value = [123]
    repo_mock.list.return_value = []
    await scheduler._tick()
    repo_mock.list.assert_awaited_with(123)
    bot_client_mock.send_update.assert_not_called()


@pytest.mark.asyncio
async def test_scheduler_sends_update_for_gh_link(
    scheduler, repo_mock, bot_client_mock, gh_client_mock, async_session
):
    chat_id = 123
    link = LinkSchema(url="https://github.com/user/repo")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]
    gh_client_mock.get_updates.return_value = [UPDATE_MOCK]

    await scheduler._tick()

    gh_client_mock.get_updates.assert_awaited_once()
    bot_client_mock.send_update.assert_called_once()
    call_args = bot_client_mock.send_update.call_args[0][0]
    assert call_args.url == UPDATE_MOCK.url
    assert call_args.tg_chat_ids == [chat_id]
    async_session.execute.assert_awaited_once()
    async_session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_scheduler_sends_update_for_so_link(
    scheduler, repo_mock, bot_client_mock, so_client_mock, async_session
):
    chat_id = 123
    link = LinkSchema(url="https://stackoverflow.com/questions/12345/some-question")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]
    so_client_mock.get_updates.return_value = [UPDATE_MOCK]

    check_after_before_tick = scheduler._check_after
    await scheduler._tick()

    so_client_mock.get_updates.assert_awaited_once_with(12345, since=check_after_before_tick)
    bot_client_mock.send_update.assert_called_once()
    call_args = bot_client_mock.send_update.call_args[0][0]
    assert call_args.url == UPDATE_MOCK.url
    assert call_args.tg_chat_ids == [chat_id]
    async_session.execute.assert_awaited_once()
    async_session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_scheduler_no_update_for_link_with_no_updates(
    scheduler, repo_mock, bot_client_mock, gh_client_mock, async_session
):
    chat_id = 123
    link = LinkSchema(url="https://github.com/user/repo")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]
    gh_client_mock.get_updates.return_value = []

    await scheduler._tick()

    gh_client_mock.get_updates.assert_awaited_once()
    bot_client_mock.send_update.assert_not_called()
    async_session.execute.assert_not_called()
    async_session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_scheduler_sends_update_only_to_correct_user(
    scheduler, repo_mock, bot_client_mock, gh_client_mock, async_session
):
    chat_id1, chat_id2 = 123, 456
    link1 = LinkSchema(url="https://github.com/user/repo1")
    link2 = LinkSchema(url="https://github.com/user/repo2")

    repo_mock.all_users.return_value = [chat_id1, chat_id2]
    repo_mock.list.side_effect = [[link1], [link2]]

    update_mock = MagicMock()
    update_mock.created_at = dt.datetime.now(dt.UTC)
    update_mock.url = "http://some.url/to/update"
    gh_client_mock.get_updates.side_effect = [[update_mock], []]

    await scheduler._tick()

    assert gh_client_mock.get_updates.call_count == 2
    bot_client_mock.send_update.assert_called_once()
    call_args = bot_client_mock.send_update.call_args[0][0]
    assert call_args.url == update_mock.url
    assert call_args.tg_chat_ids == [chat_id1]

    async_session.execute.assert_awaited_once()
    async_session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_scheduler_ignores_unsupported_link(
    scheduler, repo_mock, bot_client_mock, gh_client_mock, so_client_mock, async_session
):
    chat_id = 123
    link = LinkSchema(url="https://unsupported.com/page")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]

    await scheduler._tick()

    gh_client_mock.get_updates.assert_not_called()
    so_client_mock.get_updates.assert_not_called()
    bot_client_mock.send_update.assert_not_called()
    async_session.execute.assert_not_called()


@pytest.mark.asyncio
async def test_scheduler_handles_invalid_so_url(
    scheduler, repo_mock, bot_client_mock, so_client_mock, async_session
):
    chat_id = 123
    link = LinkSchema(url="https://stackoverflow.com/questions/invalid")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]

    await scheduler._tick()

    so_client_mock.get_updates.assert_not_called()
    bot_client_mock.send_update.assert_not_called()
    async_session.execute.assert_not_called()


@pytest.mark.asyncio
async def test_scheduler_sends_multiple_updates(
    scheduler, repo_mock, bot_client_mock, gh_client_mock, async_session
):
    chat_id = 123
    link = LinkSchema(url="https://github.com/user/repo")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]

    update1 = MagicMock()
    update1.created_at = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=1)
    update1.type = "push"
    update1.title = "new commit"
    update1.url = "http://some.url/to/update1"
    update1.user = "some_user"
    update1.body = "commit message 1"
    update1.question_title = "Some SO question"

    update2 = MagicMock()
    update2.created_at = dt.datetime.now(dt.UTC)
    update2.type = "pull_request"
    update2.title = "new pr"
    update2.url = "http://some.url/to/update2"
    update2.user = "another_user"
    update2.body = "pr message"
    update2.question_title = "Some SO question"

    updates = [update1, update2]

    gh_client_mock.get_updates.return_value = updates

    await scheduler._tick()

    assert bot_client_mock.send_update.call_count == 2
    async_session.execute.assert_awaited_once()
    async_session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_scheduler_uses_link_last_updated_as_since(
    scheduler, repo_mock, gh_client_mock,
):
    chat_id = 123
    last_updated = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
    link = LinkSchema(url="https://github.com/user/repo", last_updated=last_updated)
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]
    gh_client_mock.get_updates.return_value = []

    await scheduler._tick()

    gh_client_mock.get_updates.assert_awaited_once_with("user/repo", since=last_updated)


@pytest.mark.asyncio
async def test_scheduler_correct_description_for_gh_link(
    scheduler, repo_mock, bot_client_mock, gh_client_mock
):
    chat_id = 123
    link = LinkSchema(url="https://github.com/user/repo")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]
    gh_client_mock.get_updates.return_value = [UPDATE_MOCK]

    await scheduler._tick()

    expected_description = (
        f'New {UPDATE_MOCK.type} in GitHub repository: "{UPDATE_MOCK.title}"\n'
        f'URL: {UPDATE_MOCK.url}\n'
        f"User: {UPDATE_MOCK.user}\n"
        f'At: {UPDATE_MOCK.created_at.strftime("%Y-%m-%d %H:%M:%S")} UTC\n'
        f"Preview:\n{UPDATE_MOCK.body[:200]}"
    )

    bot_client_mock.send_update.assert_called_once()
    call_args = bot_client_mock.send_update.call_args[0][0]
    assert call_args.description == expected_description


@pytest.mark.asyncio
async def test_scheduler_correct_description_for_so_link(
    scheduler, repo_mock, bot_client_mock, so_client_mock
):
    chat_id = 123
    link = LinkSchema(url="https://stackoverflow.com/questions/12345/some-question")
    repo_mock.all_users.return_value = [chat_id]
    repo_mock.list.return_value = [link]
    so_client_mock.get_updates.return_value = [UPDATE_MOCK]

    await scheduler._tick()

    expected_description = (
        f'New {UPDATE_MOCK.type} in StackOverflow question: "{UPDATE_MOCK.question_title}"\n'
        f"User: {UPDATE_MOCK.user}\n"
        f'At: {UPDATE_MOCK.created_at.strftime("%Y-%m-%d %H:%M:%S")} UTC\n'
        f"Preview:\n{UPDATE_MOCK.body[:200]}"
    )

    bot_client_mock.send_update.assert_called_once()
    call_args = bot_client_mock.send_update.call_args[0][0]
    assert call_args.description == expected_description


@pytest.mark.asyncio
async def test_aclose(scheduler, gh_client_mock, so_client_mock) -> None:
    await scheduler.aclose()
    gh_client_mock.aclose.assert_awaited_once()
    so_client_mock.aclose.assert_awaited_once()


@patch("asyncio.sleep", new_callable=AsyncMock)
@pytest.mark.asyncio
async def test_run_forever(mock_sleep, scheduler) -> None:
    scheduler._tick = AsyncMock(side_effect=[None, asyncio.CancelledError])

    with pytest.raises(asyncio.CancelledError):
        await scheduler.run_forever()

    assert scheduler._tick.call_count == 2
    assert mock_sleep.call_count == 1
    mock_sleep.assert_called_once_with(scheduler._interval)
