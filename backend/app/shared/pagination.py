from math import ceil
from sqlalchemy import func, select


def page_response(items, page, page_size, total):
    pages = max(1, min(10000, ceil(total / page_size)))
    return {
        "items": items,
        "page": page,
        "pageSize": page_size,
        "hasMore": page < pages,
        "totalPages": pages,
    }


async def paginate(session, query, page=1, page_size=20):
    total = await session.scalar(
        select(func.count()).select_from(query.order_by(None).subquery())
    )
    values = list(
        (
            await session.scalars(query.offset((page - 1) * page_size).limit(page_size))
        ).all()
    )
    return values, total
