from fastapi import APIRouter

from . import auth
from . import database
from . import demo
from . import graph
from . import health
from . import ontology
from . import ontology_change
from . import ontology_query
from . import ontology_resolution
from . import ontology_update
from . import quality
from . import release
from . import pipeline
from . import review
from . import review_ai
from . import storage
from . import system
from . import workbench
from . import curated_demo

api_router = APIRouter(prefix="/api")
api_router.include_router(auth.router)
api_router.include_router(health.router)
api_router.include_router(review.router)
api_router.include_router(review_ai.router)
api_router.include_router(ontology.router)
api_router.include_router(ontology_query.router)
api_router.include_router(ontology_resolution.router)
api_router.include_router(ontology_change.router)
api_router.include_router(ontology_update.router)
api_router.include_router(quality.router)
api_router.include_router(release.router)
api_router.include_router(database.router)
api_router.include_router(demo.router)
api_router.include_router(pipeline.router)
api_router.include_router(storage.router)
api_router.include_router(system.router)
api_router.include_router(workbench.router)
api_router.include_router(curated_demo.router)
api_router.include_router(graph.router)

__all__ = ["api_router"]
