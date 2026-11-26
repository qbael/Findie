"""Seed one synthetic approved conversation for the opt-in browser integration."""

import asyncio
import json
import os
from types import SimpleNamespace
from uuid import uuid4

from backend.app.features.authentication.service import AuthenticationService
from backend.app.features.claims.model import Claim
from backend.app.features.conversations.model import Conversation
from backend.app.features.items.model import Item
from backend.app.shared.database import init_database, close_database
from backend.app.shared.recovery import utcnow
from config.backend.settings import get_settings


async def seed():
    if os.getenv("FINDIE_INTEGRATION") != "1":
        raise SystemExit("Set FINDIE_INTEGRATION=1 for the disposable test database.")
    settings = get_settings()
    app = SimpleNamespace(state=SimpleNamespace())
    init_database(app, settings)
    try:
        async with app.state.session_factory() as session:
            nonce = uuid4().hex
            auth = AuthenticationService(session, settings)
            users = []
            for role in ("finder", "seeker"):
                user, token = await auth.sign_in(
                    {
                        "sub": role + nonce,
                        "name": role,
                        "email_verified": True,
                        "email": f"{role}-{nonce}@example.test",
                    }
                )
                users.append((user.id, token))
            (finder, finder_cookie), (seeker, seeker_cookie) = users
            item = Item(
                id=uuid4(),
                posted_by=finder,
                holder_user_id=finder,
                custody_kind="person",
                title="Ví thử nghiệm",
                public_description="Fixture",
                found_area="Thư viện",
            )
            session.add(item)
            await session.flush()
            claim = Claim(
                id=uuid4(),
                item_id=item.id,
                claimant_user_id=seeker,
                reviewer_user_id=finder,
                source_custody_version=item.custody_version,
                status="approved",
                decided_by=finder,
                decided_at=utcnow(),
            )
            session.add(claim)
            await session.flush()
            session.add(Conversation(claim_id=claim.id))
            await session.commit()
            print(
                json.dumps(
                    {
                        "conversationId": str(claim.id),
                        "finder": finder_cookie,
                        "seeker": seeker_cookie,
                    }
                )
            )
    finally:
        await close_database(app)


if __name__ == "__main__":
    asyncio.run(seed())
