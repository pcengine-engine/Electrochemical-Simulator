"""Single-worker, authenticated Beta API bound to the existing scientific routes."""
import os

from ..beta.contract import CONTRACT
from .reasoning_app import create_app
from .uncertainty_execution import attach as attach_uncertainty


def factory():
    app = create_app(os.environ['PHYSIMESH_JOB_DB'], os.environ['PHYSIMESH_API_TOKEN'])
    attach_uncertainty(app)
    from ..beta.report import attach as attach_report
    attach_report(app)
    from ..beta.comparison import attach as attach_comparison
    attach_comparison(app)
    from ..generalized.api import attach as attach_generalized
    from ..generalized.report import attach as attach_generalized_report
    attach_generalized(app)
    attach_generalized_report(app)
    from .research_integration import attach as attach_research
    attach_research(app)

    @app.get("/v1/beta/contract")
    def contract():
        return CONTRACT

    return app
