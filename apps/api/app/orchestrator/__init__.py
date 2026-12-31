from app.orchestrator.execution_context import ExecutionContext

__all__ = ["InvestigationRouter", "ExecutionContext"]


def __getattr__(name: str):
    if name == "InvestigationRouter":
        from app.orchestrator.router import InvestigationRouter

        return InvestigationRouter
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
