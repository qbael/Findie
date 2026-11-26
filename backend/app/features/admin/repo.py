from sqlalchemy import select, func, or_
from backend.app.features.users.model import ApplicationUser
from backend.app.features.items.model import Item
from backend.app.features.images.model import ItemImage
from backend.app.features.custody.model import CustodyEvent
from backend.app.features.reception_points.model import ReceptionPoint, PointStaff


class AdminRepo:
    def __init__(self, session):
        self.session = session

    async def count(self, model, *filters):
        return await self.session.scalar(
            select(func.count()).select_from(model).where(*filters)
        )

    async def overview(self):
        specs = [
            ("totalItems", Item, ()),
            ("activeItems", Item, (Item.lifecycle == "active",)),
            ("returnedItems", Item, (Item.lifecycle == "returned",)),
            ("hiddenItems", Item, (Item.publication_state == "hidden",)),
            ("totalUsers", ApplicationUser, ()),
            ("activeUsers", ApplicationUser, (ApplicationUser.disabled_at.is_(None),)),
            (
                "disabledUsers",
                ApplicationUser,
                (ApplicationUser.disabled_at.is_not(None),),
            ),
            ("totalHubs", ReceptionPoint, ()),
            ("activeHubs", ReceptionPoint, (ReceptionPoint.active,)),
            ("totalCustodyEvents", CustodyEvent, ()),
            ("totalHandovers", CustodyEvent, (CustodyEvent.event_kind == "returned",)),
        ]
        return {
            name: await self.count(model, *filters) for name, model, filters in specs
        }

    async def users(self, query, page, size):
        statement = select(ApplicationUser)
        if query and query.strip():
            pattern = "%" + query.strip() + "%"
            statement = statement.where(
                or_(
                    ApplicationUser.display_name.ilike(pattern),
                    ApplicationUser.normalized_email.ilike(pattern),
                )
            )
        total = await self.session.scalar(
            select(func.count()).select_from(statement.subquery())
        )
        values = list(
            (
                await self.session.scalars(
                    statement.order_by(
                        ApplicationUser.created_at.desc(), ApplicationUser.id
                    )
                    .offset((page - 1) * size)
                    .limit(size)
                )
            ).all()
        )
        counts = (
            dict(
                (
                    await self.session.execute(
                        select(Item.posted_by, func.count())
                        .where(Item.posted_by.in_([u.id for u in values]))
                        .group_by(Item.posted_by)
                    )
                ).all()
            )
            if values
            else {}
        )
        return values, counts, total

    async def user(self, user_id, locked=False):
        statement = select(ApplicationUser).where(ApplicationUser.id == user_id)
        return await self.session.scalar(
            statement.with_for_update() if locked else statement
        )

    async def items(self, query, lifecycle, publication, page, size):
        statement = (
            select(Item, ApplicationUser, ReceptionPoint)
            .join(ApplicationUser, ApplicationUser.id == Item.posted_by)
            .outerjoin(ReceptionPoint, ReceptionPoint.id == Item.holder_point_id)
        )
        if query and query.strip():
            pattern = "%" + query.strip() + "%"
            statement = statement.where(
                or_(
                    Item.title.ilike(pattern),
                    Item.public_description.ilike(pattern),
                    Item.found_area.ilike(pattern),
                )
            )
        if lifecycle:
            statement = statement.where(Item.lifecycle == lifecycle)
        if publication:
            statement = statement.where(Item.publication_state == publication)
        total = await self.session.scalar(
            select(func.count()).select_from(statement.subquery())
        )
        rows = (
            await self.session.execute(
                statement.order_by(Item.created_at.desc(), Item.id)
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()
        images = (
            list(
                (
                    await self.session.scalars(
                        select(ItemImage)
                        .where(ItemImage.item_id.in_([row[0].id for row in rows]))
                        .order_by(ItemImage.position)
                    )
                ).all()
            )
            if rows
            else []
        )
        return rows, images, total

    async def image(self, item_id, image_id):
        return await self.session.scalar(
            select(ItemImage)
            .where(ItemImage.item_id == item_id, ItemImage.id == image_id)
            .with_for_update()
        )

    async def user_by_email(self, email):
        return await self.session.scalar(
            select(ApplicationUser).where(
                ApplicationUser.normalized_email == email.strip().upper()
            )
        )
