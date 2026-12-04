import pytest
from agents.base_agent import BaseAgent


class FakeDB:
    def __init__(self):
        self.records = []
        self.flush_count = 0

    def add(self, record):
        self.records.append(record)

    async def flush(self):
        self.flush_count += 1


class AllowGovernance:
    async def authorize(self, agent_id, operation, resource):
        return True


class DenyGovernance:
    async def authorize(self, agent_id, operation, resource):
        return False


class BrokenDB(FakeDB):
    async def flush(self):
        raise RuntimeError("database unavailable")


class EchoAgent(BaseAgent):
    async def _execute(self, **kwargs):
        return {"ok": True, "resource": kwargs["resource"]}


class FailingAgent(BaseAgent):
    async def _execute(self, **kwargs):
        raise RuntimeError("execution failed")


@pytest.mark.asyncio
async def test_run_logs_success_and_resource():
    db = FakeDB()
    agent = EchoAgent("agent-1", "echo", db_session=db, governance_agent=AllowGovernance())

    result = await agent.run("inspect", resource="resource-1", detail="full")

    assert result == {"ok": True, "resource": "resource-1"}
    assert len(db.records) == 1
    record = db.records[0]
    assert record.agent_id == "agent-1"
    assert record.action == "inspect"
    assert record.input_data == {"resource": "resource-1", "detail": "full"}
    assert record.output_data == result
    assert record.authorized is True
    assert record.error is None
    assert db.flush_count == 1


@pytest.mark.asyncio
async def test_run_logs_execution_failure():
    db = FakeDB()
    agent = FailingAgent("agent-1", "failing", db_session=db, governance_agent=AllowGovernance())

    with pytest.raises(RuntimeError, match="execution failed"):
        await agent.run("inspect", resource="resource-1")

    assert len(db.records) == 1
    assert db.records[0].error == "execution failed"
    assert db.records[0].input_data == {"resource": "resource-1"}
    assert db.flush_count == 1


@pytest.mark.asyncio
async def test_run_works_without_database_session():
    agent = EchoAgent("agent-1", "echo", governance_agent=AllowGovernance())

    result = await agent.run("inspect")

    assert result["ok"] is True


@pytest.mark.asyncio
async def test_authorization_denial_is_logged_and_execution_is_blocked():
    db = FakeDB()
    agent = EchoAgent("agent-1", "echo", db_session=db, governance_agent=DenyGovernance())

    from app.core.exceptions import PolicyViolationError

    with pytest.raises(PolicyViolationError, match="not permitted"):
        await agent.run("inspect", resource="resource-1")

    assert len(db.records) == 1
    assert db.records[0].authorized is False
    assert db.records[0].error == "Authorization denied"


@pytest.mark.asyncio
async def test_activity_log_failure_does_not_replace_successful_result():
    agent = EchoAgent("agent-1", "echo", db_session=BrokenDB(), governance_agent=AllowGovernance())

    result = await agent.run("inspect", resource="resource-1")

    assert result == {"ok": True, "resource": "resource-1"}
