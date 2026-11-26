from fastapi import APIRouter
from backend.app.features.authentication.controller import router as authentication
from backend.app.features.users.controller import router as users
from backend.app.features.items.controller import router as items
from backend.app.features.images.controller import router as images
from backend.app.features.search.controller import router as search
from backend.app.features.claims.controller import router as claims
from backend.app.features.conversations.controller import router as conversations
from backend.app.features.conversations.realtime import router as realtime
from backend.app.features.intakes.controller import router as intakes
from backend.app.features.custody.controller import router as custody
from backend.app.features.reception_points.controller import router as reception_points
from backend.app.features.saved_searches.controller import router as saved_searches
from backend.app.features.notifications.controller import router as notifications
from backend.app.features.admin.controller import router as admin
from backend.app.infrastructure.jobs import router as jobs

router = APIRouter()
for feature in (
    authentication,
    users,
    items,
    images,
    search,
    claims,
    conversations,
    realtime,
    intakes,
    custody,
    reception_points,
    saved_searches,
    notifications,
    admin,
    jobs,
):
    router.include_router(feature)
